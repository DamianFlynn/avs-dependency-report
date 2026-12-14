import assert from 'node:assert/strict';
import {test} from 'node:test';
import {readFileSync, mkdirSync} from 'node:fs';
import {lookup, select} from '/tool/src/engine.mjs';
import {DockerDatasource} from '/usr/local/renovate/dist/modules/datasource/docker/index.js';
import {HttpBase} from '/usr/local/renovate/dist/util/http/http.js';
import {extractPackageFile} from '/usr/local/renovate/dist/modules/manager/custom/regex/index.js';
import {validateConfig} from '/usr/local/renovate/dist/config/validation.js';
import * as github from '/usr/local/renovate/dist/modules/platform/github/index.js';
import {githubApi} from '/usr/local/renovate/dist/modules/platform/github/common.js';
import {GlobalConfig} from '/usr/local/renovate/dist/config/global.js';
import {setCustomEnv} from '/usr/local/renovate/dist/util/env.js';
import {execFileSync} from 'node:child_process';

const config = JSON.parse(readFileSync('/fixtures/writer.json', 'utf8'));
const rows = JSON.parse(readFileSync('/fixtures/inventory.json', 'utf8'));
test('pinned upstream version matches manifest', () => {
  assert.equal(JSON.parse(readFileSync('/usr/local/renovate/package.json')).version,
               JSON.parse(readFileSync('/tool/toolchain.json')).version);
});
test('fixed configuration validates against pinned Renovate', async () => {
  const result = await validateConfig('global', config);
  assert.deepEqual(result.errors, []); assert.deepEqual(result.warnings, []);
});
test('actual RE2 manager extracts exact pin and package and can see the replacement', async () => {
  const manager = config.force.customManagers[0];
  for (const version of ['0.31.0', '0.31.2']) {
    const text = readFileSync('/fixtures/source.bicep', 'utf8').replace('0.31.0', version);
    const result = await extractPackageFile(text, 'nested/sample.bicep', manager);
    assert.equal(result.deps.length, 1);
    assert.equal(result.deps[0].currentValue, version);
    assert.equal(result.deps[0].packageName, 'mcr.microsoft.com/bicep/avm/res/storage/storage-account');
  }
});
test('patch-only selection requires current tag and rejects missing results', () => {
  const releases = ['0.31.0','0.31.2','0.32.0','1.0.0','0.31.3-beta'].map(version=>({version}));
  assert.equal(select('0.31.0', releases), '0.31.2');
  assert.equal(select('0.31.2', releases), '0.31.2');
  for (const data of [null, [], [{version:'1.0.0'}]]) assert.throws(()=>select('0.31.0',data));
});
test('real Docker datasource with mocked HTTP handles tags and fails closed on bad responses', async () => {
  const original = HttpBase.prototype.request;
  try {
    for (const status of [200,401,404,429,'malformed','timeout']) {
      const calls=[];
      HttpBase.prototype.request = async function(url, options) {
        calls.push(url);
        assert.ok(String(url).startsWith('https://mcr.microsoft.com/'));
        assert.equal(options.noAuth, true);
        if (status === 'timeout') throw Object.assign(Error('mock timeout'), {code:'ETIMEDOUT'});
        if (String(url).includes('/tags/list')) return {statusCode:status === 'malformed' ? 200 : status,
          headers:{},body:{tags:status === 'malformed' ? 'bad' : ['0.31.0','0.31.2','0.32.0']}};
        return {statusCode:404,headers:{},body:{}};
      };
      if (status === 200) assert.equal((await lookup(rows, new DockerDatasource()))[0].selected, '0.31.2');
      else await assert.rejects(()=>lookup(rows, new DockerDatasource()));
      assert.ok(calls.length);
    }
  } finally { HttpBase.prototype.request = original; }
});
test('pinned GitHub platform sends one PR request and reads issues even with dashboards disabled', async () => {
  const savedQuery = githubApi.requestGraphql, savedPost = githubApi.postJson;
  const calls = [];
  try {
    mkdirSync('/tmp/avm-upstream-test', {recursive:true});
    execFileSync('git',['init','-q','-b','trunk','/tmp/avm-upstream-test/remote']);
    execFileSync('git',['-C','/tmp/avm-upstream-test/remote','-c','user.name=Fixture','-c','user.email=fixture@example.invalid',
                        'commit','--allow-empty','-qm','Synthetic remote']);
    setCustomEnv({GIT_CONFIG_COUNT:'1',GIT_CONFIG_KEY_0:'url.file:///tmp/avm-upstream-test/remote.insteadOf',
                  GIT_CONFIG_VALUE_0:'https://github.com/owner/fixture.git'});
    GlobalConfig.set({baseDir:'/tmp/avm-upstream-test',localDir:'/tmp/avm-upstream-test', platform:'github', endpoint:'https://api.github.com/'});
    githubApi.requestGraphql = async (query, options) => {
      assert.equal(options.variables.owner, 'owner');
      assert.equal(options.variables.name, 'fixture');
      assert.ok(query.includes('issues(')); // read permission cannot simply be wished away
      return {data:{repository:{id:'fixture-id',nameWithOwner:'owner/fixture',isFork:false,isArchived:false,
        defaultBranchRef:{name:'trunk',target:{oid:'a'.repeat(40)}},issues:{nodes:[]}}}};
    };
    githubApi.postJson = async (route, options) => {
      calls.push({route,body:options.body});
      assert.equal(route,'repos/owner/fixture/pulls');
      return {body:{number:1,node_id:'fixture-pr',state:'open',title:options.body.title,body:options.body.body,
        head:{ref:'avm-deps/pins',sha:'b'.repeat(40)},base:{ref:'trunk'}}};
    };
    await github.initPlatform({token:'ghs_FAKE',username:'fixture-bot[bot]',gitAuthor:'Fixture <fixture@example.invalid>'});
    await github.initRepo({repository:'owner/fixture',renovateUsername:'fixture-bot[bot]',cloneSubmodules:false});
    const pr = await github.createPr({sourceBranch:'avm-deps/pins',targetBranch:'trunk',prTitle:'Update public AVM pins',
      prBody:'Synthetic test',labels:[],platformPrOptions:{usePlatformAutomerge:false}});
    assert.equal(pr.number,1); assert.equal(calls.length,1);
    assert.equal(calls[0].body.head,'owner:avm-deps/pins');
    assert.equal(calls[0].body.base,'trunk');
  } finally {
    githubApi.requestGraphql = savedQuery; githubApi.postJson = savedPost;
    setCustomEnv({});
    github.resetConfigs(); GlobalConfig.reset();
  }
});
