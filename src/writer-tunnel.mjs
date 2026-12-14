// Tool-owned host policy; HTTPS remains end-to-end, so this is not a path filter.
import {gateway} from './tunnel.mjs';
export const targets = Object.freeze(['api.github.com:443', 'github.com:443', 'mcr.microsoft.com:443']);
if (process.argv[1]?.endsWith('/writer-tunnel.mjs')) {
  gateway(undefined, targets).listen(8080, '0.0.0.0', () => process.stdout.write('ready\n'));
}
