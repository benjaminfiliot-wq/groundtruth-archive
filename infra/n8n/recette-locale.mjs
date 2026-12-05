// À exécuter uniquement dans une instance n8n jetable (voir PRODUCTION.md).
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { setTimeout as sleep } from 'node:timers/promises';

const api = 'http://api:8000';
const n8n = 'http://127.0.0.1:5678';
const token = process.env.GT_PROOF_TOKEN;
assert.ok(token);
let cookie;

async function call(origin, path, body, expected = 200) {
  const headers = {};
  if (origin === n8n && path.startsWith('/rest/') && cookie) headers.Cookie = cookie;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const response = await fetch(origin + path, {
    method: body === undefined ? 'GET' : 'POST', headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(15000),
  });
  const text = await response.text();
  assert.equal(response.status, expected, path);
  if (path === '/rest/owner/setup') cookie = response.headers.getSetCookie()[0].split(';')[0];
  return JSON.parse(text);
}
const rest = async (path, body) => (await call(n8n, `/rest${path}`, body)).data;

async function sdk(name) {
  process.env.GROUNDTRUTH_N8N_API_URL = api;
  const graph = (await import(`./gt-${name}.workflow.ts`)).default.toJSON();
  // Avant fusion de la PR #51, la source SDK contient encore l'URL de développement.
  return name === 'api' ? JSON.parse(JSON.stringify(graph).replaceAll('http://host.docker.internal:8100', api)) : graph;
}

async function publish(graph) {
  const { name, nodes, connections, settings = {} } = graph;
  const workflow = await rest('/workflows', { name, nodes, connections, settings });
  const active = await rest(`/workflows/${workflow.id}/activate`, { versionId: workflow.versionId });
  assert.equal(active.activeVersionId, workflow.versionId);
  return workflow.id;
}

const payload = { pack: 'fictif', baseline: 'baseline.yaml', candidate: 'candidate.yaml', repeats: 1, request_id: 'preuve-block-fictive' };

if (process.argv[2] === 'restauration') {
  // La restauration doit déchiffrer le Header Auth ; le même request_id ne doit rien créer.
  const [stored] = await call(api, '/runs');
  const restored = await call(n8n, '/webhook/preuve-api', { method: 'POST', path: '/runs', body: payload });
  assert.equal(restored.status, 200);
  assert.equal(restored.data.duplicate, true);
  assert.equal(restored.data.id, stored.id);
  assert.equal((await call(api, '/runs')).length, 1);
  console.log(`Restauration : webhook publié et Header Auth déchiffré, rejeu ${stored.id} sans nouveau run`);
  process.exit(0);
}

await call(n8n, '/rest/owner/setup', {
  email: 'recette@groundtruth.invalid', firstName: 'Recette', lastName: 'Fictive',
  password: `R3cette!${randomUUID()}`,
});
const { id: project } = await rest('/projects/personal');
const tables = `/projects/${project}/data-tables`;
const table = await rest(tables, {
  name: 'Groundtruth — alertes',
  columns: Object.entries({ decision: 'string', priorite: 'string', cas_critiques_regresses: 'number',
    cas_regresses: 'number', liste_cas: 'string', message: 'string', recu_le: 'string' })
    .map(([name, type]) => ({ name, type })),
});
const notifier = await sdk('notifier');
assert.equal(notifier.nodes.find((node) => node.type === 'n8n-nodes-base.noOp').disabled, true);
const notifierId = await publish(notifier);
const router = await sdk('routage');
router.nodes.find((node) => node.type === 'n8n-nodes-base.executeWorkflow').parameters.workflowId.value = notifierId;
const routerId = await publish(router);

const credential = await rest('/credentials', {
  name: 'Groundtruth API (preuve)', type: 'httpHeaderAuth',
  data: { name: 'Authorization', value: `Bearer ${token}` },
});
const apiGraph = await sdk('api');
const postNodes = apiGraph.nodes.filter((node) => node.parameters?.method === 'POST');
assert.equal(postNodes.length, 2);
for (const node of postNodes) {
  Object.assign(node.parameters, { authentication: 'genericCredentialType', genericAuthType: 'httpHeaderAuth' });
  node.credentials = { httpHeaderAuth: { id: credential.id, name: credential.name } };
}
const apiId = await publish(apiGraph);
const invoke = {
  id: randomUUID(), name: 'Fixture interne', type: 'n8n-nodes-base.webhook', typeVersion: 2.2, position: [0, 0],
  webhookId: randomUUID(), parameters: { httpMethod: 'POST', path: 'preuve-api', responseMode: 'lastNode', responseData: 'firstEntryJson' },
};
const execute = {
  id: randomUUID(), name: 'Appeler GT — API', type: 'n8n-nodes-base.executeWorkflow', typeVersion: 1.4, position: [240, 0],
  parameters: { source: 'database', workflowId: { __rl: true, mode: 'id', value: apiId },
    workflowInputs: { mappingMode: 'defineBelow', value: Object.fromEntries(['method', 'path', 'body'].map((key) => [key, `={{ $json.body.${key} }}`])) },
    options: { waitForSubWorkflow: true } },
};
await publish({ name: 'Recette interne — API', nodes: [invoke, execute], connections: {
  [invoke.name]: { main: [[{ node: execute.name, type: 'main', index: 0 }]] },
} });
async function viaN8n(method, path, body = {}) {
  // La publication est asynchrone : réessayer seulement si n8n dit que la route n'existe pas.
  for (let retry = 0; ; retry++) {
    try {
      return await call(n8n, '/webhook/preuve-api', { method, path, body });
    } catch (error) {
      if (error.actual !== 404 || retry >= 19) throw error;
      await sleep(500);
    }
  }
}

await call(api, '/runs', payload, 401);
assert.equal((await viaN8n('GET', '/orchestration/status')).status, 200);
const first = await viaN8n('POST', '/runs', payload);
assert.equal(first.status, 200);
assert.equal(first.data.duplicate, false);
const replay = await viaN8n('POST', '/runs', payload);
assert.equal(replay.status, 200);
assert.equal(replay.data.duplicate, true);
assert.equal(replay.data.id, first.data.id);
let rows = [];
for (let retry = 0; retry < 30 && rows.length === 0; retry++) {
  rows = (await rest(`${tables}/${table.id}/rows`)).data;
  if (!rows.length) await sleep(500);
}
assert.equal(rows.length, 1);
assert.equal(rows[0].decision, 'BLOCK');
assert.equal(rows[0].priorite, 'haute');
const runs = await call(api, '/runs');
assert.equal(runs.length, 1);
const run = await call(api, `/runs/${first.data.id}`);
assert.equal(run.verdict.decision, 'BLOCK');
const review = { run_id: run.id, case_id: run.verdict.cases.find((entry) => entry.status === 'regressed').case_id, label: 'ko', note: 'Revue fictive' };
assert.equal((await viaN8n('POST', '/reviews', review)).status, 200);
assert.equal((await call(api, '/reviews')).length, 1);
const executions = {};
for (const [name, id, count] of [['routeur', routerId, 1], ['notificateur', notifierId, 1], ['api', apiId, 4]]) {
  const result = await rest(`/executions?filter=${encodeURIComponent(JSON.stringify({ workflowId: id }))}`);
  assert.equal(result.results.length, count);
  assert.ok(result.results.every((entry) => entry.status === 'success'));
  executions[name] = { workflow: id, executions: result.results.map((entry) => entry.id) };
}
assert.equal((await rest(`${tables}/${table.id}/rows`)).data.length, 1);
console.log(JSON.stringify({ run: run.id, decision: run.verdict.decision, replay: replay.data.duplicate,
  alerte: { id: rows[0].id, priorite: rows[0].priorite }, revue: review.case_id, ...executions }, null, 2));
