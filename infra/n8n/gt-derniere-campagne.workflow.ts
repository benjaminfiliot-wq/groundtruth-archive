import { expr, ifElse, node, trigger, workflow } from "@n8n/workflow-sdk";

const apiUrl = "http://host.docker.internal:8100";

const start = trigger({
  type: "n8n-nodes-base.executeWorkflowTrigger",
  version: 1.3,
  config: { name: "Recevoir la demande", parameters: { inputSource: "passthrough" } },
  output: [{}],
});

const latest = node({
  type: "n8n-nodes-base.httpRequest",
  version: 4.5,
  config: {
    name: "Lire la dernière campagne",
    parameters: {
      method: "GET",
      authentication: "none",
      url: apiUrl + "/runs?limit=1",
      options: { response: { response: { fullResponse: true, responseFormat: "json" } }, timeout: 15000 },
    },
  },
  output: [{ body: [{ id: "campagne-fictive" }] }],
});

const found = ifElse({
  version: 2.4,
  config: {
    name: "La campagne existe-t-elle ?",
    parameters: {
      conditions: {
        options: { caseSensitive: true, leftValue: "", typeValidation: "strict", version: 2 },
        conditions: [{
          leftValue: expr('{{ $json.body[0]?.id ?? "" }}'),
          operator: { type: "string", operation: "notEmpty", singleValue: true },
        }],
        combinator: "and",
      },
    },
  },
  output: [{ body: [{ id: "campagne-fictive" }] }],
});

const detail = node({
  type: "n8n-nodes-base.httpRequest",
  version: 4.5,
  config: {
    name: "Lire le verdict complet",
    parameters: {
      method: "GET",
      authentication: "none",
      url: expr('{{ "http://host.docker.internal:8100/runs/" + encodeURIComponent($json.body[0].id) }}'),
      options: { redirect: { redirect: { followRedirects: false } }, timeout: 15000 },
    },
  },
  output: [{ id: "campagne-fictive", status: "done", finished_at: "2026-12-03T02:00:00Z", verdict: { decision: "PASS", cases: [] } }],
});

const summarize = node({
  type: "n8n-nodes-base.code",
  version: 2,
  config: {
    name: "Résumer le verdict et les régressions",
    parameters: {
      mode: "runOnceForEachItem",
      jsCode: `const run = $json;
const verdict = run.verdict;
return { json: {
  id: run.id ?? null,
  statut: run.status ?? null,
  date: run.finished_at ?? run.created_at ?? null,
  verdict: verdict?.decision ?? null,
  raisons: verdict?.reasons ?? [],
  regressions: (verdict?.cases ?? [])
    .filter(testCase => testCase.status === "regressed")
    .map(testCase => ({ id: testCase.case_id, critique: testCase.critical === true })),
} };`,
    },
  },
  output: [{ id: "campagne-fictive", statut: "done", date: "2026-12-03T02:00:00Z", verdict: "PASS", raisons: [], regressions: [] }],
});

export default workflow("gt-derniere-campagne", "GT — dernière campagne")
  .add(start).to(latest).to(found.onTrue(detail.to(summarize)).onFalse(summarize));
