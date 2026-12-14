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
