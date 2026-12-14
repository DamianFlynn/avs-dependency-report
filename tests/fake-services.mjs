// Synthetic GitHub, git smart HTTP and MCR. Test-only; no external sockets.
import https from 'node:https';
import {readFileSync, mkdirSync, cpSync} from 'node:fs';
import {execFileSync, spawnSync} from 'node:child_process';
const repo = '/tmp/repos/owner/fixture.git';
mkdirSync('/tmp/repos/owner', {recursive:true});
cpSync('/seed', repo, {recursive:true});
const git = (...args) => execFileSync('git', ['--git-dir=' + repo, ...args], {encoding:'utf8'}).trim();
git('config', 'http.receivepack', 'true');
const head = ref => git('rev-parse', ref);
const pulls = [];
const records = [];
let deny = false;
let denyIssues = false;
function render(p) {
  return {...p, node_id:'synthetic', state:'open', labels:[], assignees:[], requested_reviewers:[],
    user:{login:'fixture-bot[bot]'}, auto_merge:null, merged_at:null, closed_at:null,
    created_at:new Date().toISOString(), updated_at:new Date().toISOString(),
    html_url:'https://github.com/owner/fixture/pull/' + p.number,
    head:{ref:p.branch, sha:head(p.branch), repo:{full_name:'owner/fixture'}},
    base:{ref:'trunk', sha:head('trunk'), repo:{full_name:'owner/fixture'}}};
}
https.createServer({key:readFileSync('/tls/key.pem'),cert:readFileSync('/tls/cert.pem')}, async (req,res) => {
  const chunks=[]; for await (const chunk of req) chunks.push(chunk);
  const bytes=Buffer.concat(chunks), url=new URL(req.url,'https://fixture.invalid');
  const path=url.pathname, host=req.headers.host;
  const send=(code,value)=>{res.writeHead(code,{'content-type':'application/json'});res.end(JSON.stringify(value));};
  records.push([host,req.method,path]);
  try {
    if(path==='/test/records') return send(200,records);
    if(path==='/test/deny') {deny=true;return send(200,{});}
    if(path==='/test/deny-issues') {denyIssues=true;return send(200,{});}
    if(path==='/test/allow-issues') {denyIssues=false;return send(200,{});}
    if(path==='/test/allow') {deny=false;return send(200,{});}
    if(path==='/test/reset') {for(const p of pulls) git('update-ref','-d','refs/heads/'+p.branch);pulls.length=0;return send(200,{});}
    if(path==='/test/race') {
      const commit=spawnSync('git',['--git-dir='+repo,'-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit-tree',head('trunk^{tree}'),'-p',head('trunk')],{input:'base moved\n',encoding:'utf8'});
      git('update-ref','refs/heads/trunk',commit.stdout.trim());return send(200,{});
    }
    if(host==='mcr.microsoft.com') {
      if(deny) return send(403,{});
      if(path==='/v2/') return send(200,{});
      if(path==='/v2/bicep/avm/res/storage/storage-account/tags/list') return send(200,{tags:['0.31.0','0.31.2','0.32.0','1.0.0','0.31.3-beta']});
      return send(404,{});
    }
    if(host==='github.com') {
      const result=spawnSync('git',['http-backend'], {input:bytes,maxBuffer:20e6,env:{...process.env,
        GIT_PROJECT_ROOT:'/tmp/repos',GIT_HTTP_EXPORT_ALL:'1',REMOTE_USER:'fixture',
        REQUEST_METHOD:req.method,PATH_INFO:path,QUERY_STRING:url.search.slice(1),
        CONTENT_TYPE:req.headers['content-type']||'',CONTENT_LENGTH:String(bytes.length),
        HTTP_CONTENT_ENCODING:req.headers['content-encoding']||'',GIT_PROTOCOL:req.headers['git-protocol']||''}});
      const offset=result.stdout.indexOf('\r\n\r\n');
      const headers={};let status=200;
      for(const line of result.stdout.subarray(0,offset).toString().split('\r\n')) {
        const colon=line.indexOf(':'); const key=line.slice(0,colon); const value=line.slice(colon+1).trim();
        if(key==='Status') status=parseInt(value);else headers[key]=value;
      }
      res.writeHead(status,headers);res.end(result.stdout.subarray(offset+4));return;
    }
    if(host!=='api.github.com') return send(403,{});
    const body=bytes.length?JSON.parse(bytes):{};
    if(path==='/graphql' && body.query.includes('issues(')) {
      records.push(['permission', 'read', 'issues']);
      if(denyIssues) return send(200,{errors:[{type:'FORBIDDEN',message:'Resource not accessible by integration'}],data:null});
    }
    if(path==='/graphql') return send(200,{data:body.query.includes('viewer')?
      {viewer:{login:'fixture-bot[bot]',databaseId:1}}:
      {repository:{id:'fixture',nameWithOwner:'owner/fixture',isFork:false,isArchived:false,hasIssuesEnabled:true,
        autoMergeAllowed:false,mergeCommitAllowed:true,squashMergeAllowed:true,rebaseMergeAllowed:true,
        defaultBranchRef:{name:'trunk',target:{oid:head('trunk')}},
        issues:{nodes:[],pageInfo:{hasNextPage:false}},vulnerabilityAlerts:{nodes:[]}}}});
    if(path==='/installation/repositories') return send(200,{total_count:1,repositories:[{full_name:'owner/fixture'}]});
    const prefix='/repos/owner/fixture';
    if(path===prefix) return send(200,{full_name:'owner/fixture',default_branch:'trunk',fork:false,archived:false});
    if(path===prefix+'/pulls') {
      if(req.method==='POST') {pulls.push({number:pulls.length+1,branch:body.head.replace('owner:',''),title:body.title,body:body.body});return send(201,render(pulls.at(-1)));}
      return send(200,pulls.map(render));
    }
    if(path===prefix+'/pulls/1/files') return send(200,git('diff','--name-only','trunk',pulls[0].branch).split('\n').map(filename=>({filename,status:'modified'})));
    if(path===prefix+'/pulls/1') return send(200,render(pulls[0]));
    if(path.startsWith(prefix+'/contents/')) return send(200,{encoding:'base64',content:execFileSync('git',['--git-dir='+repo,'show',url.searchParams.get('ref')+':'+decodeURIComponent(path.slice((prefix+'/contents/').length))]).toString('base64')});
    if(path.startsWith(prefix+'/commits/')) return send(200,{sha:head(decodeURIComponent(path.slice((prefix+'/commits/').length)))});
    if(path.startsWith(prefix+'/git/commits/')) return send(200,{sha:head(path.slice((prefix+'/git/commits/').length))});
    if(path===prefix+'/git/trees' && req.method==='POST') {
      const env={...process.env,GIT_INDEX_FILE:'/tmp/fixture-index'};
      const indexed=(...args)=>execFileSync('git',['--git-dir='+repo,...args],{env,encoding:'utf8'}).trim();
      indexed('read-tree',body.base_tree);
      for(const entry of body.tree) indexed('update-index','--add','--cacheinfo',entry.mode+','+entry.sha+','+entry.path);
      return send(201,{sha:indexed('write-tree')});
    }
    if(path===prefix+'/git/commits' && req.method==='POST') {
      const sha=execFileSync('git',['--git-dir='+repo,'-c','user.name=Fixture','-c','user.email=fixture@example.invalid',
        'commit-tree',body.tree,...body.parents.flatMap(parent=>['-p',parent])],{input:body.message,encoding:'utf8'}).trim();
      return send(201,{sha});
    }
    if(path===prefix+'/git/refs' && req.method==='POST') {
      git('update-ref',body.ref,body.sha);return send(201,{ref:body.ref});
    }
    if(path.startsWith(prefix+'/git/refs/heads/') && req.method==='PATCH') {
      git('update-ref','refs/heads/'+path.slice((prefix+'/git/refs/heads/').length),body.sha);return send(200,{});
    }
    // Renovate pushes through git; API ref reads are available, all other writes fail.
    const match=path.match(/\/(?:git\/)?(matching-refs|refs?)\/(heads\/.*)$/);
    if(match) {
      const values=git('for-each-ref','--format=%(refname) %(objectname)','refs/'+match[2]).split('\n').filter(Boolean).map(line=>{const [ref,sha]=line.split(' ');return {ref,object:{sha}};});
      return send(match[1]==='matching-refs'||values.length?200:404,match[1]==='matching-refs'?values:values[0]||{});
    }
    console.log('UNHANDLED',req.method,path);send(404,{});
  } catch(error) {console.log('FIXTURE_ERROR',String(error));send(500,{});}
}).listen(443,'0.0.0.0',()=>console.log('ready'));
