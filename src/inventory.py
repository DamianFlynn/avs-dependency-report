"""Small, independently authored Bicep lexer; unsupported syntax fails visibly."""
import json
import re
from pathlib import Path

MODULE = re.compile(r'avm/(res|ptn|utl)/[a-z0-9-]+(?:/[a-z0-9-]+)+')
VERSION = re.compile(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def modules(text):
    value = json.loads(text)
    require(isinstance(value, list) and 0 < len(value) <= 50, 'allowlist-size')
    require(all(isinstance(x, str) and MODULE.fullmatch(x) for x in value), 'allowlist-path')
    require(len(value) == len(set(value)), 'allowlist-duplicate')
    return sorted(value)


def tokens(text):
    """Lex strings as indivisible tokens, recursively skipping interpolation bodies.

    This is lexical coverage, not Bicep type/expression validation. Expressions
    never contribute declaration tokens. Preserve source offsets without decoding.
    """
    size = len(text)

    def dollars(i):
        end = i
        while end < size and text[end] == '$':
            end += 1
            require(end - i <= 64, 'string-dollar-limit')
        return end - i if end > i and text.startswith("'''", end) else 0

    def comment(i):
        if text.startswith('//', i):
            end = text.find('\n', i + 2)
            return size if end < 0 else end
        end = text.find('*/', i + 2)
        require(end >= 0, 'unclosed-comment')
        return end + 2

    def expression(i, depth):
        require(depth <= 64, 'string-nesting-limit')
        start = i
        closing = ['}']
        pairs = {'{': '}', '[': ']', '(': ')'}
        while i < size:
            if text.startswith(('//', '/*'), i):
                i = comment(i)
            elif dollars(i) or text[i] == "'":
                _, i = string(i, depth + 1)
            elif text[i] in pairs:
                closing.append(pairs[text[i]])
                require(len(closing) <= 128, 'expression-nesting-limit')
                i += 1
            elif text[i] in '})]':
                require(text[i] == closing[-1], 'interpolation-delimiter')
                closing.pop()
                if not closing:
                    require(bool(text[start:i].strip()), 'empty-interpolation')
                    return i + 1
                i += 1
            else:
                i += 1
        raise ValueError('unclosed-interpolation')

    def string(start, depth=0):
        require(depth <= 64, 'string-nesting-limit')
        count = dollars(start)
        interpolated_multi = count > 0
        multi = interpolated_multi or text.startswith("'''", start)
        interpolation_allowed = interpolated_multi or not multi
        i = start + (count + 3 if interpolated_multi else 3 if multi else 1)
        kind = 'multiline' if multi else 'string'
        opener = '$' * max(count, 1) + '{'
        while i < size:
            if interpolation_allowed and text.startswith(opener, i):
                kind = 'interpolated'
                i = expression(i + len(opener), depth + 1)
            elif multi and text.startswith("'''", i):
                # The last three quotes in a run close a multiline literal;
                # any preceding quotes in that run belong to its value.
                while i < size and text[i] == "'":
                    i += 1
                return kind, i
            elif not multi and text[i] == "'":
                return kind, i + 1
            elif not multi and text[i] == '\\':
                require(i + 1 < size and text[i + 1] not in '\r\n', 'invalid-string-escape')
                require(text[i + 1] in "nrt\\'$u", 'invalid-string-escape')
                i += 2
            else:
                require(multi or text[i] not in '\r\n', 'newline-in-string')
                i += 1
        raise ValueError('unclosed-multiline-string' if multi else 'unclosed-string')

    result, i = [], 0
    while i < size:
        if text[i].isspace():
            i += 1
        elif text.startswith(('//', '/*'), i):
            i = comment(i)
        elif dollars(i) or text[i] == "'":
            start = i
            kind, i = string(i)
            # Only ordinary noninterpolated strings can be module references.
            result.append((kind, text[start + 1:i - 1], start, i))
        elif text[i].isalpha() or text[i] == '_':
            start = i
            while i < size and (text[i].isalnum() or text[i] == '_'):
                i += 1
            result.append(('identifier', text[start:i], start, i))
        else:
            result.append(('punctuation', text[i], i, i + 1))
            i += 1
    return result


def alias_is_public(file, root):
    directory = file.parent
    while True:
        config = directory / 'bicepconfig.json'
        if config.exists():
            # MVP intentionally accepts strict JSON only, never guesses JSONC semantics.
            value = json.loads(config.read_text())
            require(isinstance(value, dict), 'alias-config-object')
            alias = value.get('moduleAliases', {}).get('br', {}).get('public')
            if alias is not None:
                require(alias == {'registry': 'mcr.microsoft.com', 'modulePath': 'bicep'},
                        'public-alias-override')
            return
        if directory == root:
            return
        directory = directory.parent


def scan(root, requested):
    root = Path(root).resolve()
    rows = []
    for path in sorted(root.rglob('*')):
        if '.git' in path.relative_to(root).parts:
            continue
        require(not path.is_symlink(), 'source-symlink')
        if not path.is_file() or path.suffix != '.bicep':
            continue
        raw = path.read_bytes()
        require(b'\r' not in raw and not raw.startswith(b'\xef\xbb\xbf'), 'source-byte-format')
        text = raw.decode('utf-8')
        require(len(text) <= 2_000_000, 'source-too-large')
        stream = tokens(text)
        for i, token in enumerate(stream):
            if token[:2] == ('identifier', 'import'):
                raise ValueError('import-not-supported-in-mvp')
            if token[:2] != ('identifier', 'module'):
                continue
            tail = stream[i + 1:i + 4]
            require(len(tail) == 3 and tail[0][0] == 'identifier' and
                    tail[1][0] == 'string' and tail[2][1] == '=', 'module-syntax')
            ref = tail[1][1]
            require('${' not in ref and '\\' not in ref and '\n' not in ref, 'dynamic-reference')
            item = dict(file=path.relative_to(root).as_posix(), reference=ref,
                        line=text.count('\n', 0, token[2]) + 1,
                        start=tail[1][2] + 1, end=tail[1][3] - 1)
            if ref.startswith('br/public:'):
                alias_is_public(path, root)
                public = ref[len('br/public:'):]
            elif ref.startswith('br:mcr.microsoft.com/bicep/'):
                public = ref[len('br:mcr.microsoft.com/bicep/'):]
            else:
                if ref.startswith(('br:', 'br/', 'ts:', 'ts/')):
                    item['status'] = 'excluded-external'
                else:
                    require((path.parent / ref).resolve().is_relative_to(root), 'local-path-escape')
                    item['status'] = 'local'
                rows.append(item)
                continue
            module, sep, version = public.rpartition(':')
            require(sep and MODULE.fullmatch(module) and VERSION.fullmatch(version), 'public-pin-format')
            item.update(module=module, version=version,
                        status='checked' if module in requested else 'not-allowlisted')
            # Exact lexical prefix is unique even in comments/strings: safe for Renovate's regex.
            prefix = text[token[2]:tail[1][3]]
            require('\n' not in prefix and text.count(prefix) == 1, 'ambiguous-or-multiline-module')
            item['match'] = prefix
            rows.append(item)
    require(any(row['status'] == 'checked' for row in rows), 'no-allowlisted-references')
    return rows
