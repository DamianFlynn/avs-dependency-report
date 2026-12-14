// A narrow CONNECT gateway; target policy comes from this tool, never caller input.
import http from 'node:http';
import net from 'node:net';

export function gateway(connect = net.connect) {
  const server = http.createServer((request, response) => {
    response.writeHead(403); response.end();
  });
  server.on('connect', (request, downstream, initial) => {
    if (request.url !== 'mcr.microsoft.com:443' || request.headers['proxy-authorization']) {
      downstream.end('HTTP/1.1 403 Forbidden\r\n\r\n');
      return;
    }
    const upstream = connect({host: 'mcr.microsoft.com', port: 443});
    upstream.setTimeout(30000, () => upstream.destroy());
    downstream.setTimeout(30000, () => downstream.destroy());
    upstream.on('error', () => downstream.destroy());
    downstream.on('error', () => upstream.destroy());
    upstream.on('connect', () => {
      downstream.write('HTTP/1.1 200 Connection Established\r\n\r\n');
      if (initial.length) upstream.write(initial);
      downstream.pipe(upstream); upstream.pipe(downstream);
    });
    upstream.on('close', () => downstream.destroy());
    downstream.on('close', () => upstream.destroy());
  });
  return server;
}
if (process.argv[1]?.endsWith('/tunnel.mjs')) {
  gateway().listen(8080, '0.0.0.0', () => process.stdout.write('ready\n'));
}
