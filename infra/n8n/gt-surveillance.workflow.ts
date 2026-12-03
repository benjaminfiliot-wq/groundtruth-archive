import { workflow, node, trigger, sticky, expr, ifElse } from '@n8n/workflow-sdk';

const clock = trigger({
  type: "n8n-nodes-base.scheduleTrigger",
  version: 1.4,
  config: {
    name: "Déclencher la surveillance",
    parameters: {
      rule: {
        interval: [
          { field: "minutes", minutesInterval: 5 }
        ]
      }
    }
  },
  output: [
    {}
  ]
});

const kuma = trigger({
  type: "n8n-nodes-base.webhook",
  version: 2.2,
  config: {
    name: "Recevoir le signal Uptime Kuma",
    parameters: { httpMethod: "POST", path: "groundtruth-surveillance", responseMode: "onReceived" }
  },
  output: [
    { body: { heartbeat: { status: 0 } } }
  ]
});

// Sous-workflow « GT — API » : remplacer l’identifiant avant publication.

const apiStatus = node({
  type: "n8n-nodes-base.executeWorkflow",
  version: 1.4,
  config: {
    name: "Vérifier l’API",
    parameters: {
      source: "database",
      workflowId: { __rl: true, mode: "id", value: "A_RENSEIGNER_GT_API" },
      workflowInputs: {
        mappingMode: "defineBelow",
        value: { method: "GET", path: "/orchestration/status", body: expr("{{ ({}) }}") },
        schema: [
          {
            id: "method",
            displayName: "method",
            required: false,
            defaultMatch: false,
            display: true,
            type: "string",
            canBeUsedToMatch: true
          },
          {
            id: "path",
            displayName: "path",
            required: false,
            defaultMatch: false,
            display: true,
            type: "string",
            canBeUsedToMatch: true
          },
          {
            id: "body",
            displayName: "body",
            required: false,
            defaultMatch: false,
            display: true,
            type: "object",
            canBeUsedToMatch: true
          }
        ]
      },
      mode: "each",
      options: { waitForSubWorkflow: true }
    }
  },
  output: [
    {
      ok: true,
      status: 200,
      data: { api: "ok", ollama: true, queue: { queued: 0, running: 0 }, last_run: null, reviews_pending: 0 },
      error: null
    }
  ]
});

const ollamaStatus = node({
  type: "n8n-nodes-base.httpRequest",
  version: 4.5,
  config: {
    name: "Vérifier Ollama",
    retryOnFail: true,
    maxTries: 3,
    waitBetweenTries: 5000,
    onError: "continueErrorOutput",
    parameters: {
      method: "GET",
      url: "http://host.docker.internal:11434/api/version",
      options: {
        timeout: 5000,
        response: { response: { fullResponse: true, neverError: true, responseFormat: "json" } }
      }
    }
  },
  output: [
    { statusCode: 200, body: { version: "0.0.0" } }
  ]
});

const previous = node({
  type: "n8n-nodes-base.dataTable",
  version: 1.1,
  config: {
    name: "Lire l’état précédent",
    alwaysOutputData: true,
    parameters: {
      resource: "row",
      operation: "get",
      dataTableId: { __rl: true, mode: "name", value: "Groundtruth — état des services" },
      matchType: "anyCondition",
      filters: {
        conditions: [
          { keyName: "service", condition: "eq", keyValue: "API" },
          { keyName: "service", condition: "eq", keyValue: "Ollama" }
        ]
      },
      returnAll: false,
      limit: 2
    }
  },
  output: [
    { service: "API", etat: "disponible", depuis: "2026-12-03T02:00:00+01:00", detail: "HTTP 200" }
  ]
});

const changes = node({
  type: "n8n-nodes-base.code",
  version: 2,
  config: {
    name: "Détecter les changements d’état",
    parameters: {
      mode: "runOnceForAllItems",
      jsCode: `const old = new Map($input.all().map(({ json }) => [json.service, json]));
const api = $("Vérifier l’API").first().json;
const ollama = $("Lire la sonde Ollama").first().json;
const current = [
  { service: "API", up: api.ok && api.data?.api === "ok", status: api.status },
  { service: "Ollama", up: ollama?.statusCode === 200 && typeof ollama.body?.version === "string", status: ollama?.statusCode }
];
const allUp = current.every(service => service.up);
const hadOutage = current.some(service => old.get(service.service)?.etat === "indisponible");
return current.flatMap(({ service, up, status }) => {
  const etat = up ? "disponible" : "indisponible";
  const last = old.get(service);
  if (last?.etat === etat) return [];
  return [{ json: {
    service, etat, depuis: $now.toISO(),
    detail: status ? "HTTP " + status : "Service injoignable",
    notify: Boolean(last) || !up,
    recover: allUp && hadOutage
  }}];
});`
    }
  },
  output: [
    {
      service: "API",
      etat: "disponible",
      depuis: "2026-12-03T02:00:00+01:00",
      detail: "HTTP 200",
      notify: true,
      recover: true
    }
  ]
});

const probe = node({
  type: "n8n-nodes-base.set",
  version: 3.4,
  config: {
    name: "Lire la sonde Ollama",
    parameters: {
      mode: "manual",
      includeOtherFields: false,
      assignments: {
        assignments: [
          {
            id: "statusCode",
            name: "statusCode",
            value: expr("{{ $json.statusCode ?? 0 }}"),
            type: "number"
          },
          { id: "body", name: "body", value: expr("{{ $json.body ?? {} }}"), type: "object" }
        ]
      }
    }
  },
  output: [
    { statusCode: 200, body: { version: "0.0.0" } }
  ]
});

const report = ifElse({
  version: 2.2,
  config: {
    name: "Notifier le changement ?",
    parameters: {
      conditions: {
        options: { caseSensitive: true, leftValue: "", typeValidation: "strict" },
        conditions: [
          {
            leftValue: expr("{{ $json.notify }}"),
            operator: { type: "boolean", operation: "true", singleValue: true }
          }
        ],
        combinator: "and"
      }
    }
  },
  output: [
    {
      service: "API",
      etat: "disponible",
      depuis: "2026-12-03T02:00:00+01:00",
      detail: "HTTP 200",
      notify: true,
      recover: true
    }
  ]
});

// Sous-workflow « GT — notifier » : remplacer l’identifiant avant publication.

const send = node({
  type: "n8n-nodes-base.executeWorkflow",
  version: 1.4,
  config: {
    name: "Journaliser le changement d’état",
    parameters: {
      source: "database",
      workflowId: { __rl: true, mode: "id", value: "A_RENSEIGNER_GT_NOTIFIER" },
      workflowInputs: {
        mappingMode: "defineBelow",
        value: {
          priorite: expr("{{ $json.etat === \"indisponible\" ? \"haute\" : \"normale\" }}"),
          titre: expr("{{ $json.service + \" : \" + $json.etat }}"),
          message: expr("{{ $json.detail }}"),
          lien: "",
          verdict: expr("{{ ({}) }}")
        },
        schema: [
          {
            id: "priorite",
            displayName: "priorite",
            required: false,
            defaultMatch: false,
            display: true,
            type: "string",
            canBeUsedToMatch: true
          },
          {
            id: "titre",
            displayName: "titre",
            required: false,
            defaultMatch: false,
            display: true,
            type: "string",
            canBeUsedToMatch: true
          },
          {
            id: "message",
            displayName: "message",
            required: false,
            defaultMatch: false,
            display: true,
            type: "string",
            canBeUsedToMatch: true
          },
          {
            id: "lien",
            displayName: "lien",
            required: false,
            defaultMatch: false,
            display: true,
            type: "string",
            canBeUsedToMatch: true
          },
          {
            id: "verdict",
            displayName: "verdict",
            required: false,
            defaultMatch: false,
            display: true,
            type: "object",
            canBeUsedToMatch: true
          }
        ]
      },
      mode: "each",
      options: { waitForSubWorkflow: true }
    }
  },
  output: [
    { success: true, data: { id: 1 } }
  ]
});

const save = node({
  type: "n8n-nodes-base.dataTable",
  version: 1.1,
  config: {
    name: "Mémoriser l’état",
    parameters: {
      resource: "row",
      operation: "upsert",
      dataTableId: { __rl: true, mode: "name", value: "Groundtruth — état des services" },
      matchType: "allConditions",
      filters: {
        conditions: [
          {
            keyName: "service",
            condition: "eq",
            keyValue: expr("{{ $(\"Notifier le changement ?\").item.json.service }}")
          }
        ]
      },
      columns: {
        mappingMode: "defineBelow",
        value: {
          service: expr("{{ $(\"Notifier le changement ?\").item.json.service }}"),
          etat: expr("{{ $(\"Notifier le changement ?\").item.json.etat }}"),
          depuis: expr("{{ $(\"Notifier le changement ?\").item.json.depuis }}"),
          detail: expr("{{ $(\"Notifier le changement ?\").item.json.detail }}")
        },
        schema: [
          {
            id: "service",
            displayName: "service",
            required: false,
            defaultMatch: false,
            display: true,
            type: "string",
            canBeUsedToMatch: true
          },
          {
            id: "etat",
            displayName: "etat",
            required: false,
            defaultMatch: false,
            display: true,
            type: "string",
            canBeUsedToMatch: true
          },
          {
            id: "depuis",
            displayName: "depuis",
            required: false,
            defaultMatch: false,
            display: true,
            type: "string",
            canBeUsedToMatch: true
          },
          {
            id: "detail",
            displayName: "detail",
            required: false,
            defaultMatch: false,
            display: true,
            type: "string",
            canBeUsedToMatch: true
          }
        ]
      }
    }
  },
  output: [
    { service: "API", etat: "disponible", depuis: "2026-12-03T02:00:00+01:00", detail: "HTTP 200" }
  ]
});

const shouldRecover = ifElse({
  version: 2.2,
  config: {
    name: "Tous les services sont-ils rétablis ?",
    parameters: {
      conditions: {
        options: { caseSensitive: true, leftValue: "", typeValidation: "strict" },
        conditions: [
          {
            leftValue: expr("{{ $(\"Notifier le changement ?\").item.json.recover }}"),
            operator: { type: "boolean", operation: "true", singleValue: true }
          }
        ],
        combinator: "and"
      }
    }
  },
  output: [
    { service: "API", etat: "disponible", depuis: "2026-12-03T02:00:00+01:00", detail: "HTTP 200" }
  ]
});

const failed = node({
  type: "n8n-nodes-base.dataTable",
  version: 1.1,
  config: {
    name: "Lire les échecs nocturnes",
    executeOnce: true,
    parameters: {
      resource: "row",
      operation: "get",
      dataTableId: { __rl: true, mode: "name", value: "Groundtruth — historique des campagnes" },
      matchType: "allConditions",
      filters: {
        conditions: [
          { keyName: "statut", condition: "eq", keyValue: "echec" },
          { keyName: "trigger", condition: "eq", keyValue: "n8n-nuit" }
        ]
      },
      orderBy: true, orderByColumn: "fin", orderByDirection: "DESC",
      returnAll: false,
      limit: 50
    }
  },
  output: [
    {
      id: 1,
      statut: "echec",
      trigger: "n8n-nuit",
      run_id: "run-fictif",
      pack: "artisans-btp",
      baseline: "targets/stub-v1.yaml",
      candidate: "targets/stub-v1.yaml"
    }
  ]
});

const recent = node({
  type: "n8n-nodes-base.filter",
  version: 2.2,
  config: {
    name: "Retenir les échecs récents",
    parameters: {
      conditions: {
        options: { caseSensitive: true, leftValue: "", typeValidation: "strict" },
        conditions: [
          {
            leftValue: expr("{{ Date.parse($json.fin) >= $now.minus({ days: 7 }).toMillis() }}"),
            operator: { type: "boolean", operation: "true", singleValue: true }
          }
        ],
        combinator: "and"
      }
    }
  },
  output: [
    {
      run_id: "run-fictif",
      pack: "artisans-btp",
      baseline: "targets/stub-v1.yaml",
      candidate: "targets/stub-v1.yaml"
    }
  ]
});

// Sous-workflow « GT — campagne nocturne » : remplacer l’identifiant avant publication.

const retry = node({
  type: "n8n-nodes-base.executeWorkflow",
  version: 1.4,
  config: {
    name: "Relancer la campagne nocturne",
    parameters: {
      source: "database",
      workflowId: { __rl: true, mode: "id", value: "A_RENSEIGNER_GT_CAMPAGNE_NOCTURNE" },
      workflowInputs: {
        mappingMode: "defineBelow",
        value: {
          run_id: expr("{{ $json.run_id }}"),
          pack: expr("{{ $json.pack }}"),
          baseline: expr("{{ $json.baseline }}"),
          candidate: expr("{{ $json.candidate }}")
        },
        schema: [
          {
            id: "run_id",
            displayName: "run_id",
            required: false,
            defaultMatch: false,
            display: true,
            type: "string",
            canBeUsedToMatch: true
          },
          {
            id: "pack",
            displayName: "pack",
            required: false,
            defaultMatch: false,
            display: true,
            type: "string",
            canBeUsedToMatch: true
          },
          {
            id: "baseline",
            displayName: "baseline",
            required: false,
            defaultMatch: false,
            display: true,
            type: "string",
            canBeUsedToMatch: true
          },
          {
            id: "candidate",
            displayName: "candidate",
            required: false,
            defaultMatch: false,
            display: true,
            type: "string",
            canBeUsedToMatch: true
          }
        ]
      },
      mode: "each",
      options: { waitForSubWorkflow: false }
    }
  },
  output: [
    {
      run_id: "run-fictif",
      pack: "artisans-btp",
      baseline: "targets/stub-v1.yaml",
      candidate: "targets/stub-v1.yaml"
    }
  ]
});

const note = sticky("## GT — surveillance\nLe signal Kuma déclenche les mêmes sondes que le minuteur. La première observation saine initialise l’état. Le retour des deux services relance jusqu’à 50 échecs nocturnes des sept derniers jours.", [apiStatus, ollamaStatus], { color: 4 });

export default workflow('gt-surveillance', 'GT — surveillance')
  .add(clock)
  .to(apiStatus)
  .to(ollamaStatus)
  .to(probe)
  .to(previous)
  .to(changes)
  .to(report.onTrue(send.to(save)).onFalse(save))
  .add(save.to(shouldRecover.onTrue(failed.to(recent).to(retry))))
  .add(ollamaStatus.onError(probe))
  .add(kuma)
  .to(apiStatus)
  .group('Sonder les services', [apiStatus, ollamaStatus, probe], { description: 'Vérifie Groundtruth et la version Ollama sans génération.' })
  .group('Détecter les transitions', [previous, changes, report], { description: 'Compare les sondes au dernier état mémorisé par service.' })
  .group('Relancer après le retour', [failed, recent, retry], { description: 'Relance les échecs nocturnes récents via la campagne nocturne.' })
  .add(note);
