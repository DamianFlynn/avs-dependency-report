// Upstream Renovate is imported from its immutable official image, never the caller.
import {readFileSync, writeFileSync} from 'node:fs';
import {DockerDatasource} from '/usr/local/renovate/dist/modules/datasource/docker/index.js';
import {api as semver} from '/usr/local/renovate/dist/modules/versioning/semver/index.js';
import {init} from '/usr/local/renovate/dist/util/cache/memory/index.js';
import {init as initLogger} from '/usr/local/renovate/dist/logger/index.js';
await initLogger();
// Direct datasource use does not run Renovate's CLI bootstrap.
(await import('/usr/local/renovate/dist/proxy.js')).bootstrap();

export function select(current, releases) {
  if (!Array.isArray(releases) || !releases.length) throw Error('missing-releases');
  const valid = releases.map(x => x.version).filter(x => /^\d+\.\d+\.\d+$/.test(x) && semver.isValid(x));
  if (!valid.includes(current)) throw Error('current-tag-not-present');
  const prefix = current.split('.').slice(0, 2).join('.') + '.';
  const patch = valid.filter(v => v.startsWith(prefix) && semver.isGreaterThan(v, current));
  return patch.sort(semver.sortVersions).at(-1) ?? current;
}

export async function lookup(rows, datasource = new DockerDatasource()) {
  init();
  const results = [];
  for (const row of rows.filter(r => r.status === 'checked')) {
    const data = await datasource.getReleases({
      packageName: 'mcr.microsoft.com/bicep/' + row.module,
      registryUrl: 'https://mcr.microsoft.com'
    });
    const selected = select(row.version, data?.releases);
    results.push({...row, selected});
  }
  if (!results.length) throw Error('no-results');
  return results;
}

if (process.argv[1]?.endsWith('/engine.mjs')) {
  try {
    const rows = JSON.parse(readFileSync('/inputs/inventory.json', 'utf8'));
    const result = await lookup(rows);
    writeFileSync('/results/selection.json', JSON.stringify(result));
  } catch {
    process.stderr.write('Lookup incomplete; no successful report.\n');
    process.exitCode = 1;
  }
}
