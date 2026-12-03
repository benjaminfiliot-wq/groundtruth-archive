import { workflow, node, trigger, sticky, expr, ifElse, newCredential } from '@n8n/workflow-sdk';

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
            value: expr("{{ \"http://host.docker.internal:8100\" + $json.path }}"),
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
            value: expr("{{ $json.method === \"GET\" || ($json.path === \"/runs\" && Boolean($json.body?.request_id)) }}"),
            type: "boolean"
          }
        ]
      }
    }
  },
  output: [
    { method: "GET", valid: true, retry: true, body: {} }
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
    { valid: true, retry: true }
  ]
});

const retryable = ifElse({
  version: 2.2,
  config: {
    name: "Autoriser les nouvelles tentatives ?",
    parameters: {
      conditions: {
        options: { caseSensitive: true, leftValue: "", typeValidation: "strict" },
        conditions: [
          {
            leftValue: expr("{{ $json.retry }}"),
            operator: { type: "boolean", operation: "true", singleValue: true }
          }
        ],
        combinator: "and"
      }
    }
  },
  output: [
    { valid: true, retry: true }
  ]
});

const retryRequest = node({
  type: "n8n-nodes-base.httpRequest",
  version: 4.5,
  config: {
    name: "Appeler avec reprise",
    credentials: { httpHeaderAuth: newCredential('Groundtruth API') },
    onError: "continueErrorOutput",
    retryOnFail: true,
    maxTries: 3,
    waitBetweenTries: 5000,
    parameters: {
      method: expr("{{ $json.method }}"),
      url: expr("{{ $json.url }}"),
      authentication: expr("{{ $json.method === \"POST\" ? \"genericCredentialType\" : \"none\" }}"),
      genericAuthType: "httpHeaderAuth",
      sendBody: expr("{{ $json.method === \"POST\" }}"),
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
    { statusCode: 200, body: { api: "ok" } }
  ]
});

const singleRequest = node({
  type: "n8n-nodes-base.httpRequest",
  version: 4.5,
  config: {
    name: "Appeler une seule fois",
    credentials: { httpHeaderAuth: newCredential('Groundtruth API') },
    onError: "continueErrorOutput",
    parameters: {
      method: expr("{{ $json.method }}"),
      url: expr("{{ $json.url }}"),
      authentication: expr("{{ $json.method === \"POST\" ? \"genericCredentialType\" : \"none\" }}"),
      genericAuthType: "httpHeaderAuth",
      sendBody: expr("{{ $json.method === \"POST\" }}"),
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
    { statusCode: 200, body: { api: "ok" } }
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

const note = sticky("## GT — API\nCentralise les délais et l’identifiant Header Auth « Groundtruth API ». Trois tentatives sur erreur de transport pour GET et POST /runs avec request_id. Une seule pour POST /reviews.", [prepare, allowed], { color: 4 });

export default workflow('gt-api', 'GT — API')
  .add(receive)
  .to(prepare)
  .to(allowed.onTrue(retryable.onTrue(retryRequest).onFalse(singleRequest)).onFalse(result))
  .add(retryRequest.onError(result))
  .add(singleRequest.onError(result))
  .add(retryRequest.to(result))
  .add(singleRequest.to(result))
  .group('Préparer la requête', [prepare, allowed], { description: 'Restreint les appels à l’API locale et vérifie la route.' })
  .group('Normaliser la réponse', [result], { description: 'Rend la même enveloppe pour une réponse HTTP ou une erreur de transport.' })
  .add(note);
