import {test} from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import {gateway} from '../src/tunnel.mjs';

test('disallowed hosts, ports and credentials never cause upstream connections', async () => {
  let calls = 0;
  const server = gateway(() => { calls++; throw Error('unexpected upstream'); });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  try {
    for (const [path,headers] of [['invalid.example:443',{}], ['mcr.microsoft.com:80',{}],
                                  ['mcr.microsoft.com:443',{'Proxy-Authorization':'secret'}]]) {
      const status = await new Promise((resolve,reject) => {
        const request = http.request({host:'127.0.0.1',port:server.address().port,method:'CONNECT',path,headers});
        request.on('connect',(response,socket)=>{ socket.destroy(); resolve(response.statusCode); });
        request.on('error',reject); request.end();
      });
      assert.equal(status,403);
    }
    assert.equal(calls,0);
  } finally { await new Promise(resolve=>server.close(resolve)); }
});

test('writer policy admits only three exact TLS hosts; rejects redirects to other origins', async () => {
  const {targets} = await import('../src/writer-tunnel.mjs');
  assert.deepEqual(targets, ['api.github.com:443','github.com:443','mcr.microsoft.com:443']);
  const calls=[];
  const {PassThrough} = await import('node:stream');
  const server=gateway(options=>{
    calls.push(options);
    const socket=new PassThrough(); socket.setTimeout=()=>{};
    queueMicrotask(()=>socket.emit('connect'));
    return socket;
  },targets);
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  try {
    for (const host of [...targets,'api.github.com:80','uploads.github.com:443','objects.githubusercontent.com:443',
                        'api.github.com.evil.invalid:443','user@github.com:443','127.0.0.1:443']) {
      const status=await new Promise((resolve,reject)=>{
        const req=http.request({host:'127.0.0.1',port:server.address().port,method:'CONNECT',path:host});
        req.on('connect',(res,socket)=>{socket.destroy();resolve(res.statusCode);});req.on('error',reject);req.end();
      });
      assert.equal(status,targets.includes(host)?200:403);
    }
    assert.deepEqual(calls,targets.map(target=>({host:target.slice(0,-4),port:443})));
  } finally {await new Promise(resolve=>server.close(resolve));}
});
