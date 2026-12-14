import assert from 'node:assert/strict';
import {test} from 'node:test';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
const {parse} = createRequire('/usr/local/renovate/package.json')('yaml');
const read = p => parse(readFileSync('/tool/' + p, 'utf8'));
const pin = 'DamianFlynn/avs-dependency-report@251d0d0aa3d3d26a3b7dae82fc669196e51b8de7';
const guard = "github.event_name == 'workflow_dispatch' && github.ref == format('refs/heads/{0}', github.event.repository.default_branch)";
const report = read('.github/workflows/report.yml');
const propose = read('.github/workflows/propose.yml');

function contract(workflow, mode) {
  assert.deepEqual(Object.keys(workflow).sort(), ['jobs','name','on','permissions']);
  assert.deepEqual(Object.keys(workflow.on), ['workflow_call']);
  assert.deepEqual(workflow.permissions, {contents:'read'});
  assert.deepEqual(Object.keys(workflow.jobs), [mode]);
  const call = workflow.on.workflow_call, job = workflow.jobs[mode];
  assert.deepEqual(Object.keys(call).sort(), mode==='report' ? ['inputs'] : ['inputs','secrets']);
  assert.deepEqual(Object.keys(call.inputs).sort(), mode==='report' ? ['modules'] : ['approval-sha','confirm','modules']);
  for (const input of Object.values(call.inputs)) {
    assert.equal(input.required,true); assert.equal(input.type,'string'); assert.equal(input.default,undefined);
  }
  assert.deepEqual(job.permissions,{contents:'read'});
  assert.equal(job.if, guard + (mode==='report' ? '' : " && inputs.confirm == 'CREATE_ONE_AVM_PR' && github.repository == 'DamianFlynn/avs-dependency-report-smoke' && github.run_attempt == 1"));
  assert.equal(job['runs-on'],'ubuntu-24.04'); assert.equal(job['timeout-minutes'],20);
  assert.deepEqual(Object.keys(job).sort(), mode==='report'
    ? ['if','permissions','runs-on','steps','timeout-minutes']
    : ['concurrency','if','permissions','runs-on','steps','timeout-minutes']);
  assert.equal(job.steps.length,3);
  assert.deepEqual(job.steps[0],{uses:'actions/checkout@de0fac2e4500dabe0009e67214ff5f5447ce83dd',
    with:{ref:'${{ github.sha }}','persist-credentials':false}});
  const operation={id:'operation',uses:pin,with:{modules:'${{ inputs.modules }}'}};
  if(mode==='propose') {
    assert.deepEqual(Object.keys(call.secrets),['proposal_token']);
    assert.equal(call.secrets.proposal_token.required,true);
    assert.deepEqual(job.concurrency,{group:'avm-proposal-${{ github.repository }}','cancel-in-progress':false});
    operation.env={PROPOSAL_TOKEN:'${{ secrets.proposal_token }}'};
    operation.with.mode='propose'; operation.with.confirm='${{ inputs.confirm }}';
    operation.with['approval-sha']='${{ inputs.approval-sha }}';
  }
  assert.deepEqual(job.steps[1],operation);
  assert.deepEqual(job.steps[2],{uses:'actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9',
    if:"always() && steps.operation.outputs.report != ''", with:{name:mode==='report'?'avm-report':'avm-proposal',
      path:'${{ steps.operation.outputs.report }}','retention-days':3,'if-no-files-found':'error'}});
}
test('default report has no secret or write authority; proposal is explicit and serialized',()=>{
  contract(report,'report'); contract(propose,'propose');
  const action=read('action.yml');
  assert.equal(action.inputs.mode.default,'report');
  assert.equal(action.runs.steps[0].env.ACTION_HOME,'${{ github.action_path }}');
  assert.equal(action.runs.steps[0].run,'exec python3 "$ACTION_HOME/src/main.py" "$AVM_MODE"');
});
test('workflow mutations cannot widen authority or change source/tool pins',()=>{
  for(const [workflow,mode] of [[report,'report'],[propose,'propose']]) {
    for(const mutate of [w=>w.on.push={}, w=>w.on.schedule=[], w=>w.permissions.contents='write',
      w=>w.jobs[mode].permissions['id-token']='write', w=>w.jobs[mode].secrets='inherit',
      w=>w.jobs[mode].environment='production', w=>w.jobs[mode].steps[0].with.ref='main',
      w=>w.jobs[mode].steps[0].with.repository='other/repo',
      w=>w.jobs[mode].steps[0].with['persist-credentials']=true,
      w=>w.jobs[mode].steps[1].uses=pin.replace(/@.*/, '@main'),
      w=>w.jobs[mode].steps.push({run:'consumer-code'}), w=>w.jobs[mode].if='true',
      w=>w.on.workflow_call.inputs.command={type:'string',required:true}]) {
      const bad=structuredClone(workflow); mutate(bad); assert.throws(()=>contract(bad,mode));
    }
  }
});
test('caller examples are manual, pinned, read-only by default and explicitly pass only the proposal token',()=>{
  const reportCaller=read('examples/report-caller.yml');
  const proposalCaller=read('examples/proposal-caller.yml');
  for(const [w,mode] of [[reportCaller,'report'],[proposalCaller,'propose']]) {
    assert.deepEqual(Object.keys(w.on),['workflow_dispatch']);
    assert.deepEqual(w.permissions,{contents:'read'});
    assert.deepEqual(w.jobs[mode].permissions,{contents:'read'});
    assert.equal(w.jobs[mode].uses,`DamianFlynn/avs-dependency-report/.github/workflows/${mode==='propose'?'propose':'report'}.yml@fcf492b308e85cb9ab1b374693610b46936b4592`);
    assert.equal(w.on.workflow_dispatch.inputs.modules.required,true);
    assert.ok(w.jobs[mode].if.includes('github.event.repository.default_branch'));
  }
  assert.equal(reportCaller.jobs.report.secrets,undefined);
  assert.equal(proposalCaller.on.workflow_dispatch.inputs.create_one_pr.default,false);
  assert.ok(proposalCaller.jobs.propose.if.startsWith('inputs.create_one_pr == true'));
  assert.deepEqual(proposalCaller.jobs.propose.secrets,{proposal_token:'${{ secrets.AVM_PROPOSAL_TOKEN }}'});
  assert.equal(proposalCaller.jobs.propose.with.confirm,'CREATE_ONE_AVM_PR');
});
