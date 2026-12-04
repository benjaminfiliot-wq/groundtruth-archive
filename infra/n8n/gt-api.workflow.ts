import { workflow, node, trigger, sticky, expr, ifElse, switchCase } from '@n8n/workflow-sdk';
import { apiUrl } from "./gt-config.ts";

const receive = trigger({
  type: "n8n-nodes-base.executeWorkflowTrigger",
  version: 1.3,
  config: {
    name: "Recevoir la requête",
    parameters: {
      inputSource: "workflowInputs",
      workflowInputs: {
        values: [
          { name: "method", type: "string" },
          { name: "path", type: "string" },
          { name: "body", type: "object" }
        ]
      }
    }
  },
  output: [
    { method: "GET", path: "/orchestration/status", body: {} }
  ]
});

const prepare = node({
  type: "n8n-nodes-base.set",
  version: 3.4,
  config: {
    name: "Préparer la requête locale",
    parameters: {
      mode: "manual",
      includeOtherFields: false,
      assignments: {
        assignments: [
          { id: "method", name: "method", value: expr("{{ $json.method }}"), type: "string" },
          {
            id: "url",
            name: "url",
            value: expr(`{{ ${JSON.stringify(apiUrl)} + $json.path }}`),
            type: "string"
          },
          { id: "body", name: "body", value: expr("{{ $json.body ?? {} }}"), type: "object" },
          {
            id: "valid",
            name: "valid",
            value: expr("{{ typeof $json.path === \"string\" && /^(?:\\/(?:runs(?:\\/[a-zA-Z0-9_-]+)?|reviews(?:\\/queue)?|orchestration\\/status))(?:\\?[^#]*)?$/.test($json.path) && ($json.method === \"GET\" || ($json.method === \"POST\" && [\"/runs\", \"/reviews\"].includes($json.path))) }}"),
            type: "boolean"
          },
          {
            id: "retry",
            name: "retry",
            value: expr("{{ $json.path === \"/runs\" && typeof $json.body?.request_id === \"string\" && $json.body.request_id.length > 0 }}"),
            type: "boolean"
          }
        ]
      }
    }
  },
  output: [
    { method: "GET", valid: true, retry: false, body: {} }
  ]
});

const allowed = ifElse({
  version: 2.2,
  config: {
    name: "Autoriser la route ?",
    parameters: {
      conditions: {
        options: { caseSensitive: true, leftValue: "", typeValidation: "strict" },
        conditions: [
          {
            leftValue: expr("{{ $json.valid }}"),
            operator: { type: "boolean", operation: "true", singleValue: true }
          }
        ],
        combinator: "and"
      }
    }
  },
  output: [
    { method: "GET", valid: true, retry: false }
  ]
});

const selectRequest = switchCase({
  version: 3.5,
  config: {
    name: "Choisir la forme de la requête",
    parameters: {
      mode: "rules",
      rules: {
        values: [
          {
            renameOutput: true,
            outputKey: "GET",
            conditions: {
              options: { caseSensitive: true, leftValue: "", typeValidation: "strict" },
              conditions: [
                { leftValue: expr("{{ $json.method }}"), rightValue: "GET", operator: { type: "string", operation: "equals" } }
              ],
              combinator: "and"
            }
          },
          {
            renameOutput: true,
            outputKey: "POST avec reprise",
            conditions: {
              options: { caseSensitive: true, leftValue: "", typeValidation: "strict" },
              conditions: [
                { leftValue: expr("{{ $json.method === \"POST\" && $json.retry }}"), operator: { type: "boolean", operation: "true", singleValue: true } }
              ],
              combinator: "and"
            }
          }
        ]
      },
      options: { fallbackOutput: "extra", renameFallbackOutput: "POST sans reprise" }
    }
  },
  output: [{ method: "GET", valid: true, retry: false }]
});

const readRequest = node({
  type: "n8n-nodes-base.httpRequest",
  version: 4.5,
  config: {
    name: "Lire l’API (GET, avec reprise)",
    onError: "continueErrorOutput",
    retryOnFail: true,
    maxTries: 3,
    waitBetweenTries: 5000,
    parameters: {
      method: "GET",
      url: expr("{{ $json.url }}"),
      authentication: "none",
      sendBody: false,
      options: {
        timeout: 10000,
        redirect: { redirect: { followRedirects: false } },
        response: { response: { fullResponse: true, neverError: true, responseFormat: "json" } }
      }
    }
  },
  output: [{ statusCode: 200, body: { api: "ok" } }]
});

const retryRequest = node({
  type: "n8n-nodes-base.httpRequest",
  version: 4.5,
  config: {
    name: "Envoyer à l’API (POST /runs avec request_id, avec reprise)",
    onError: "continueErrorOutput",
    retryOnFail: true,
    maxTries: 3,
    waitBetweenTries: 5000,
    parameters: {
      method: "POST",
      url: expr("{{ $json.url }}"),
      authentication: "none",
      sendBody: true,
      contentType: "json",
      specifyBody: "json",
      jsonBody: expr("{{ JSON.stringify($json.body) }}"),
      options: {
        timeout: 10000,
        redirect: { redirect: { followRedirects: false } },
        response: { response: { fullResponse: true, neverError: true, responseFormat: "json" } }
      }
    }
  },
  output: [
    { statusCode: 200, body: { id: "run-fictif", status: "queued", duplicate: false } }
  ]
});

const singleRequest = node({
  type: "n8n-nodes-base.httpRequest",
  version: 4.5,
  config: {
    name: "Envoyer à l’API (POST, une seule fois)",
    onError: "continueErrorOutput",
    parameters: {
      method: "POST",
      url: expr("{{ $json.url }}"),
      authentication: "none",
      sendBody: true,
      contentType: "json",
      specifyBody: "json",
      jsonBody: expr("{{ JSON.stringify($json.body) }}"),
      options: {
        timeout: 10000,
        redirect: { redirect: { followRedirects: false } },
        response: { response: { fullResponse: true, neverError: true, responseFormat: "json" } }
      }
    }
  },
  output: [
    { statusCode: 200, body: { id: 1 } }
  ]
});

const result = node({
  type: 'n8n-nodes-base.set',
  version: 3.4,
  config: {
    name: 'Rendre le résultat HTTP',
    parameters: {
      mode: 'raw',
      jsonOutput: expr('{{ JSON.stringify({ ok: $json.statusCode >= 200 && $json.statusCode < 300, status: $json.statusCode ?? ($json.valid === false ? 400 : 0), data: $json.statusCode >= 200 && $json.statusCode < 300 ? ($json.body ?? null) : null, error: $json.statusCode >= 200 && $json.statusCode < 300 ? null : ($json.valid === false ? "Route ou méthode non autorisée" : ($json.statusCode ? "HTTP " + $json.statusCode : "API injoignable ou réponse illisible")) }) }}')
    }
  },
  output: [{ ok: true, status: 200, data: { api: 'ok' }, error: null }]
});

const note = sticky("## GT — API\nCentralise les appels à l’API locale. Trois tentatives sur erreur de transport pour GET et POST /runs avec request_id. Un seul envoi pour les autres POST. L’identifiant Header Auth « Groundtruth API » se configure sur les deux nœuds POST si un jeton est activé.", [prepare, allowed], { color: 4 });

export default workflow('gt-api', 'GT — API')
  .add(receive)
  .to(prepare)
  .to(allowed.onTrue(selectRequest
    .onCase(0, readRequest)
    .onCase(1, retryRequest)
    .onCase(2, singleRequest))
    .onFalse(result))
  .add(readRequest.onError(result))
  .add(retryRequest.onError(result))
  .add(singleRequest.onError(result))
  .add(readRequest.to(result))
  .add(retryRequest.to(result))
  .add(singleRequest.to(result))
  .group('Préparer la requête', [prepare, allowed], { description: 'Restreint les appels à l’API locale et vérifie la route.' })
  .group('Normaliser la réponse', [result], { description: 'Rend la même enveloppe pour une réponse HTTP ou une erreur de transport.' })
  .add(note);
