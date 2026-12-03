import { workflow, node, trigger, sticky, expr, ifElse, splitInBatches, nextBatch } from '@n8n/workflow-sdk';

const night = trigger({
  type: "n8n-nodes-base.scheduleTrigger",
  version: 1.4,
  config: {
    name: "Déclencher à deux heures",
    parameters: {
      rule: {
        interval: [
          { field: "days", daysInterval: 1, triggerAtHour: 2, triggerAtMinute: 0 }
        ]
      }
    }
  },
  output: [
    {}
  ]
});

const manual = trigger({
  type: "n8n-nodes-base.manualTrigger",
  version: 1,
  config: { name: "Lancer la campagne à la main" },
  output: [
    {}
  ]
});

const recover = trigger({
  type: "n8n-nodes-base.executeWorkflowTrigger",
  version: 1.3,
  config: {
    name: "Recevoir une campagne à relancer",
    parameters: {
      inputSource: "workflowInputs",
      workflowInputs: {
        values: [
          { name: "run_id", type: "string" },
          { name: "pack", type: "string" },
          { name: "baseline", type: "string" },
          { name: "candidate", type: "string" }
        ]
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

const plans = node({
  type: "n8n-nodes-base.dataTable",
  version: 1.1,
  config: {
    name: "Lire les campagnes actives",
    parameters: {
      resource: "row",
      operation: "get",
      dataTableId: { __rl: true, mode: "name", value: "Groundtruth — campagnes planifiées" },
      matchType: "allConditions",
      filters: {
        conditions: [
          { keyName: "actif", condition: "isTrue" },
          { keyName: "pack", condition: "isNotEmpty" },
          { keyName: "baseline", condition: "isNotEmpty" },
          { keyName: "candidate", condition: "isNotEmpty" }
        ]
      },
      returnAll: false,
      limit: 50
    }
  },
  output: [
    {
      id: 1,
      actif: true,
      repeats: 1,
      pack: "artisans-btp",
      baseline: "targets/stub-v1.yaml",
      candidate: "targets/stub-v1.yaml"
    }
  ]
});

const prepare = node({
  type: "n8n-nodes-base.code",
  version: 2,
  config: {
    name: "Préparer les campagnes retenues",
    parameters: {
      mode: "runOnceForAllItems",
      jsCode: `const recovery = $("Recevoir une campagne à relancer");
const original = recovery.isExecuted ? recovery.first().json : null;
const date = $now.setZone("Europe/Paris").toISODate();
const plans = $input.all();
const matches = original
  ? [plans.findIndex(({ json }) => json.pack === original.pack
      && json.baseline === original.baseline && json.candidate === original.candidate)].filter(index => index >= 0)
  : plans.map((item, index) => index);
return matches.map(index => {
  const { id, pack, baseline, candidate, repeats } = plans[index].json;
  const previousId = original?.run_id;
  const requestId = previousId
    ? (previousId.startsWith("nuit:") ? previousId : "relance:" + previousId)
    : "nuit:" + date + ":" + id;
  return {
    json: { pack, baseline, candidate, repeats, trigger: previousId ? "n8n-relance" : "n8n-nuit", request_id: requestId },
    pairedItem: { item: index }
  };
});`
    }
  },
  output: [{
    pack: "artisans-btp", baseline: "targets/stub-v1.yaml", candidate: "targets/stub-v1.yaml",
    repeats: 1, trigger: "n8n-nuit", request_id: "nuit:2026-12-03:1"
  }]
});

const loop = splitInBatches({
  version: 3,
  config: { name: "Traiter une campagne à la fois", parameters: { batchSize: 1 } },
  output: [
    {
      repeats: 1,
      pack: "artisans-btp",
      baseline: "targets/stub-v1.yaml",
      candidate: "targets/stub-v1.yaml",
      trigger: "n8n-nuit",
      request_id: "nuit:2026-12-03:1"
    }
  ]
});

// Sous-workflow « GT — API » : remplacer l’identifiant avant publication.

const launch = node({
  type: "n8n-nodes-base.executeWorkflow",
  version: 1.4,
  config: {
    name: "Lancer la campagne",
    parameters: {
      source: "database",
      workflowId: { __rl: true, mode: "id", value: "A_RENSEIGNER_GT_API" },
      workflowInputs: {
        mappingMode: "defineBelow",
        value: {
          method: "POST",
          path: "/runs",
          body: expr("{{ $json }}")
        },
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
    { ok: true, status: 200, data: { id: "run-fictif", status: "queued", duplicate: false }, error: null }
  ]
});

const capture = node({
  type: "n8n-nodes-base.code",
  version: 2,
  config: {
    name: "Préparer le suivi",
    parameters: {
      mode: "runOnceForAllItems",
      jsCode: `const plan = $("Traiter une campagne à la fois").itemMatching(0).json;
const response = $input.first().json;
const runId = response.ok ? response.data?.id : null;
return [{ json: {
  run_id: runId ?? plan.request_id,
  trigger: plan.trigger,
  pack: plan.pack, baseline: plan.baseline, candidate: plan.candidate,
  statut: runId ? "queued" : "echec",
  debut: $now.toISO(), fin: runId ? "" : $now.toISO(),
  deadline: $now.plus({ hours: 24 }).toMillis(),
  poll: Boolean(runId), verdict: {}, decision: ""
}, pairedItem: { item: 0 } }];`
    }
  },
  output: [
    {
      run_id: "run-fictif",
      trigger: "n8n-nuit",
      statut: "queued",
      decision: "",
      verdict: {},
      poll: true,
      debut: "2026-12-03T02:00:00+01:00",
      fin: "",
      deadline: 1796346000000,
      pack: "artisans-btp",
      baseline: "targets/stub-v1.yaml",
      candidate: "targets/stub-v1.yaml"
    }
  ]
});

const poll = ifElse({
  version: 2.2,
  config: {
    name: "Faut-il relire la campagne ?",
    parameters: {
      conditions: {
        options: { caseSensitive: true, leftValue: "", typeValidation: "strict" },
        conditions: [
          {
            leftValue: expr("{{ $json.poll }}"),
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
      trigger: "n8n-nuit",
      statut: "queued",
      decision: "",
      verdict: {},
      poll: true,
      debut: "2026-12-03T02:00:00+01:00",
      fin: "",
      deadline: 1796346000000,
      pack: "artisans-btp",
      baseline: "targets/stub-v1.yaml",
      candidate: "targets/stub-v1.yaml"
    }
  ]
});

const wait = node({
  type: "n8n-nodes-base.wait",
  version: 1.1,
  config: { name: "Attendre la campagne", parameters: { resume: "timeInterval", amount: 1, unit: "minutes" } },
  output: [
    {
      run_id: "run-fictif",
      trigger: "n8n-nuit",
      statut: "queued",
      decision: "",
      verdict: {},
      poll: true,
      debut: "2026-12-03T02:00:00+01:00",
      fin: "",
      deadline: 1796346000000,
      pack: "artisans-btp",
      baseline: "targets/stub-v1.yaml",
      candidate: "targets/stub-v1.yaml"
    }
  ]
});

// Sous-workflow « GT — API » : remplacer l’identifiant avant publication.

const read = node({
  type: "n8n-nodes-base.executeWorkflow",
  version: 1.4,
  config: {
    name: "Relire la campagne",
    parameters: {
      source: "database",
      workflowId: { __rl: true, mode: "id", value: "A_RENSEIGNER_GT_API" },
      workflowInputs: {
        mappingMode: "defineBelow",
        value: {
          method: "GET",
          path: expr("{{ \"/runs/\" + encodeURIComponent($json.run_id) }}"),
          body: {
            ok: true,
            status: 200,
            data: { id: "run-fictif", status: "done", verdict: { decision: "PASS" } },
            error: null
          }
        },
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
    { ok: true, status: 200, data: {}, error: null }
  ]
});

const update = node({
  type: "n8n-nodes-base.code",
  version: 2,
  config: {
    name: "Mettre à jour le suivi",
    parameters: {
      mode: "runOnceForAllItems",
      jsCode: `const previous = $("Attendre la campagne").itemMatching(0).json;
const response = $input.first().json;
const run = response.ok ? response.data : null;
const finished = run?.status === "done" && Boolean(run.verdict?.decision);
const failed = ["error", "failed"].includes(run?.status);
const expired = $now.toMillis() >= previous.deadline;
const poll = !finished && !failed && !expired;
return [{ json: {
  ...previous, poll,
  debut: run?.created_at ?? previous.debut,
  fin: poll ? "" : (run?.finished_at ?? $now.toISO()),
  statut: finished ? "done" : failed ? "echec" : expired ? "delai_depasse" : (run?.status ?? previous.statut),
  verdict: finished ? run.verdict : {},
  decision: finished ? run.verdict.decision : ""
}, pairedItem: { item: 0 } }];`
    }
  },
  output: [
    {
      run_id: "run-fictif",
      trigger: "n8n-nuit",
      statut: "done",
      decision: "PASS",
      verdict: { decision: "PASS" },
      poll: false,
      debut: "2026-12-03T02:00:00+01:00",
      fin: "",
      deadline: 1796346000000,
      pack: "artisans-btp",
      baseline: "targets/stub-v1.yaml",
      candidate: "targets/stub-v1.yaml"
    }
  ]
});

const journal = node({
  type: "n8n-nodes-base.dataTable",
  version: 1.1,
  config: {
    name: "Inscrire le résultat de la campagne",
    parameters: {
      resource: "row",
      operation: "upsert",
      dataTableId: { __rl: true, mode: "name", value: "Groundtruth — historique des campagnes" },
      matchType: "allConditions",
      filters: {
        conditions: [
          { keyName: "run_id", condition: "eq", keyValue: expr("{{ $json.run_id }}") }
        ]
      },
      columns: {
        mappingMode: "defineBelow",
        value: {
          run_id: expr("{{ $json.run_id }}"),
          trigger: expr("{{ $json.trigger }}"),
          pack: expr("{{ $json.pack }}"),
          baseline: expr("{{ $json.baseline }}"),
          candidate: expr("{{ $json.candidate }}"),
          decision: expr("{{ $json.decision }}"),
          statut: expr("{{ $json.statut }}"),
          debut: expr("{{ $json.debut }}"),
          fin: expr("{{ $json.fin }}")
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
            id: "trigger",
            displayName: "trigger",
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
          },
          {
            id: "decision",
            displayName: "decision",
            required: false,
            defaultMatch: false,
            display: true,
            type: "string",
            canBeUsedToMatch: true
          },
          {
            id: "statut",
            displayName: "statut",
            required: false,
            defaultMatch: false,
            display: true,
            type: "string",
            canBeUsedToMatch: true
          },
          {
            id: "debut",
            displayName: "debut",
            required: false,
            defaultMatch: false,
            display: true,
            type: "string",
            canBeUsedToMatch: true
          },
          {
            id: "fin",
            displayName: "fin",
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
    {
      id: 1,
      run_id: "run-fictif",
      trigger: "n8n-nuit",
      pack: "artisans-btp",
      baseline: "targets/stub-v1.yaml",
      candidate: "targets/stub-v1.yaml",
      decision: "",
      statut: "queued",
      debut: "2026-12-03T02:00:00+01:00",
      fin: ""
    }
  ]
});

// Sous-workflow « GT — routage des verdicts » : remplacer l’identifiant avant publication.

const route = node({
  type: "n8n-nodes-base.executeWorkflow",
  version: 1.4,
  config: {
    name: "Router le résultat de la campagne",
    parameters: {
      source: "database",
      workflowId: { __rl: true, mode: "id", value: "A_RENSEIGNER_GT_ROUTAGE" },
      workflowInputs: {
        mappingMode: "defineBelow",
        value: {
          verdict: expr("{{ $(\"Faut-il relire la campagne ?\").item.json.verdict }}"),
          run_id: expr("{{ $json.run_id }}"),
          livre_par_webhook: true
        },
        schema: [
          {
            id: "verdict",
            displayName: "verdict",
            required: false,
            defaultMatch: false,
            display: true,
            type: "object",
            canBeUsedToMatch: true
          },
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
            id: "livre_par_webhook",
            displayName: "livre_par_webhook",
            required: false,
            defaultMatch: false,
            display: true,
            type: "boolean",
            canBeUsedToMatch: true
          }
        ]
      },
      mode: "each",
      options: { waitForSubWorkflow: true }
    }
  },
  output: [
    { recu: true, decision: "PASS" }
  ]
});

const note = sticky("## GT — campagne nocturne\nTraite jusqu’à 50 lignes actives, une à la fois. Relit chaque minute pendant 24 h au plus. Une campagne au délai dépassé peut encore tourner dans l’API. Le webhook du moteur assure les alertes WARN et BLOCK.", [plans, prepare], { color: 4 });

export default workflow('gt-campagne-nocturne', 'GT — campagne nocturne')
  .add(night)
  .to(plans)
  .to(prepare)
  .to(loop.onEachBatch(launch.to(capture).to(poll
    .onTrue(wait.to(read).to(update))
    .onFalse(journal.to(route).to(nextBatch(loop))))))
  .add(update.to(poll))
  .add(manual)
  .to(plans)
  .add(recover)
  .to(plans)
  .group('Charger le plan', [plans, prepare], { description: 'Lit les lignes actives et retrouve la configuration planifiée lors d’une relance.' })
  .group('Soumettre à l’API', [launch, capture], { description: 'Soumet avec une clé idempotente et initialise le suivi du run.' })
  .group('Clore la campagne', [journal, route], { description: 'Enregistre le résultat, puis le transmet au routeur.' })
  .add(note);
