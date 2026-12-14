"""Public synthetic lexical cases; optional Bicep compiler oracle never restores modules."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import inventory

MODULE = 'avm/res/storage/storage-account'
REF = 'br/public:' + MODULE + ':0.31.0'
FIRST = "module first '" + REF + "' = { name: 'first' }\n"
SECOND = "module second '" + REF + "' = { name: 'second' }\n"
CASES = {
    'original_nested_comment': "var s = '${replace(p, '/*', '')}'",
    'review_interpolated_multiline': "var s = $'''${replace(p, '''/*''', '')}'''",
    'review_extra_quote': "var s = '''x''''",
    'normal': "var s = '${p}-suffix'",
    'nested': "var s = '${replace('${p}', 'a', 'b')}'",
    'nested_multiline': "var s = '${replace($'''${p}''', 'a', 'b')}'",
    'multi_nested_ordinary': "var s = $'''prefix\n${replace('${p}', 'a', 'b')}\nsuffix'''",
    'multi_nested_multi': "var s = $'''${replace($'''${p}''', 'a', 'b')}'''",
    'array_index_and_parentheses': "var a = [p]\nvar s = '${(a)[0]}'",
    'comment_inside_expression': "var s = '${replace(p, /* } ] ) ' */ 'a', 'b')}'",
    'quoted_closing_brace': "var s = '${replace(p, '}', '/*')}'",
    'escaped_interpolation': r"var s = '\${p}'",
    'escaped_quote': r"var s = 'don\'t /*'",
    'literal_multiline': "var s = '''${this is literal} /* module fake 'x' = {}'''",
    'extra_quotes_2': "var s = '''x'''''",
    'extra_quotes_3': "var s = '''x''''''",
    'extra_quotes_5': "var s = '''x''''''''",
    'interpolated_extra_quote': "var s = $'''${p}x''''",
    'module_text_in_nested_literal': "var s = '${replace(p, '''module fake 'x' = {}''', '')}'",
    'double_dollar_literal': "var s = $$'''${literal brace text}'''",
    'double_dollar_interpolation': "var s = $$'''$${replace(p, '/*', '')}'''",
    'triple_dollar_literal_and_interpolation': "var s = $$$'''${literal} $${also literal} $$${p}'''",
    'nested_double_dollar': "var s = '${replace($$'''${literal} $${p}''', 'a', 'b')}'",
    'double_dollar_extra_quote': "var s = $$'''$${p}''''",
    'review_double_dollar_split': "var a = $$'''${'''\n#FIRST_PIN#\nvar b = $$'''}'''",
}
BAD = [
    "var s = 'ordinary\nstring'", "var s = 'unclosed", "var s = '''unclosed",
    "var s = $'''${replace(p, 'x', 'y')}\n", "var s = '${p'",
    "var s = '${(p]}'", "var s = '${}'", "var s = '${p /* unclosed}'",
    "var s = '${replace(p, 'x', 'y')'", r"var s = 'bad\q'",
]


def source(value):
    # Both previous silent omissions were caused by comment/quote resynchronization.
    first = '' if '#FIRST_PIN#' in value else FIRST
    return "param p string = 'value'\n" + value.replace('#FIRST_PIN#', FIRST) + '\n' + first + "// don't hide the first pin\n/* note */\n" + SECOND


class Strings(unittest.TestCase):
    def test_inventory_preserves_both_pins_and_exact_offsets(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            for label, value in CASES.items():
                with self.subTest(case=label):
                    text = source(value)
                    (root/'main.bicep').write_text(text)
                    rows = inventory.scan(root, [MODULE])
                    self.assertEqual(len(rows), 2)
                    self.assertEqual([text[r['start']:r['end']] for r in rows], [REF, REF])
                    self.assertEqual([r['line'] for r in rows],
                                     [text[:text.index(FIRST)].count('\n')+1, text[:text.index(SECOND)].count('\n')+1])

    def test_malformed_string_boundaries_fail(self):
        for value in BAD:
            with self.subTest(value=value), self.assertRaises(ValueError):
                inventory.tokens(source(value))

    def test_dynamic_module_paths_still_fail(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            for reference in ["'br/public:${p}:0.31.0'", "$'''br/public:${p}:0.31.0'''", "'''"+REF+"'''"]:
                (root/'main.bicep').write_text("module dynamic " + reference + " = {}\n" + SECOND)
                with self.assertRaisesRegex(ValueError, 'module-syntax'):
                    inventory.scan(root,[MODULE])

    def test_depth_limit_fails_closed(self):
        value="'x'"
        for _ in range(70): value="'${"+value+"}'"
        with self.assertRaisesRegex(ValueError,'string-nesting-limit'):
            inventory.tokens(source('var s = '+value))
        with self.assertRaisesRegex(ValueError,'string-dollar-limit'):
            inventory.tokens(source('var s = ' + '$'*65 + "'''x'''"))

    def test_expression_semantics_are_not_claimed_as_validated(self):
        # Invalid expression grammar may have valid lexical boundaries. The
        # public result must disclose incomplete coverage without a compiler;
        # test_contract asserts that disclosure on the actual report path.
        stream=inventory.tokens(source("var s = '${not valid expression}'"))
        self.assertEqual(sum(t[:2]==('identifier','module') for t in stream),2)

    @unittest.skipUnless(shutil.which('bicep'), 'Bicep CLI unavailable; lexical tests still run')
    def test_bicep_compiler_oracle(self):
        version=subprocess.check_output(['bicep','--version'],text=True).strip()
        print('Compiler oracle:',version)
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            (root/'child.bicep').write_text("output id string = 'synthetic'\n")
            # Disable diagnostics unrelated to parsing. All references are local,
            # and --no-restore prevents any registry lookup even on a regression.
            config=root/'bicepconfig.json'
            config.write_text(json.dumps({'analyzers':{'core':{'enabled':False}}}))
            for label,value in CASES.items():
                with self.subTest(case=label):
                    fixture=root/'main.bicep'
                    fixture.write_text(source(value).replace(REF,'./child.bicep'))
                    result=subprocess.run(['bicep','build',str(fixture),'--no-restore','--config',str(config)],
                                          text=True,capture_output=True,timeout=30)
                    self.assertEqual(result.returncode,0,result.stderr)
                    compiled=json.loads((root/'main.json').read_text())
                    self.assertEqual(len(compiled['resources']),2)
            for value in BAD:
                with self.subTest(malformed=value):
                    fixture=root/'main.bicep'; fixture.write_text(source(value).replace(REF,'./child.bicep'))
                    result=subprocess.run(['bicep','build',str(fixture),'--no-restore','--config',str(config)],
                                          text=True,capture_output=True,timeout=30)
                    self.assertNotEqual(result.returncode,0,'oracle accepted malformed fixture')
