import { workflow, node, trigger, sticky, expr, ifElse } from '@n8n/workflow-sdk';

const receive = trigger({
  type: "n8n-nodes-base.executeWorkflowTrigger",
  version: 1.3,
  config: {
    name: "Recevoir le verdict interne",
    parameters: {
      inputSource: "workflowInputs",
      workflowInputs: {
        values: [
          { name: "verdict", type: "object" },
          { name: "run_id", type: "string" },
          { name: "livre_par_webhook", type: "boolean" }
        ]
      }
    }
  },
  output: [
    {
      verdict: { decision: "BLOCK", regressed: 1, critical_regressed: 1, cases: [] },
      run_id: "run-fictif",
      livre_par_webhook: true
    }
  ]
});

const webhook = trigger({
  type: "n8n-nodes-base.webhook",
  version: 2.2,
  config: {
    name: "Recevoir le verdict du moteur",
    parameters: {
      httpMethod: "POST",
      path: "groundtruth-alerte",
      responseMode: "lastNode",
      responseData: "firstEntryJson"
    }
  },
  output: [
    { body: { decision: "BLOCK", regressed: 1, critical_regressed: 1, cases: [] } }
  ]
});

const prepare = node({
  type: "n8n-nodes-base.set",
  version: 3.4,
  config: {
    name: "Identifier le verdict",
    parameters: {
      mode: "manual",
      includeOtherFields: false,
      assignments: {
        assignments: [
          {
            id: "verdict",
            name: "verdict",
            value: expr("{{ $json.body ?? $json.verdict ?? ($json.decision ? $json : {}) }}"),
            type: "object"
          },
          {
            id: "relay",
            name: "relay",
            value: expr("{{ $json.livre_par_webhook !== true }}"),
            type: "boolean"
          },
          { id: "run_id", name: "run_id", value: expr("{{ $json.run_id ?? \"\" }}"), type: "string" }
        ]
      }
    }
  },
  output: [
    {
      verdict: { decision: "BLOCK", regressed: 1, critical_regressed: 1, cases: [] },
      relay: true,
      run_id: ""
    }
  ]
});

const shouldNotify = ifElse({
  version: 2.2,
  config: {
    name: "Notifier ce verdict ?",
    parameters: {
      conditions: {
        options: { caseSensitive: true, leftValue: "", typeValidation: "strict" },
        conditions: [
          {
            leftValue: expr("{{ $json.relay && [\"BLOCK\",\"WARN\"].includes($json.verdict.decision) }}"),
            operator: { type: "boolean", operation: "true", singleValue: true }
          }
        ],
        combinator: "and"
      }
    }
  },
  output: [
    { verdict: { decision: "BLOCK", regressed: 1, critical_regressed: 1, cases: [] }, relay: true }
  ]
});

// Sous-workflow « GT — notifier » : remplacer l’identifiant avant publication.

const send = node({
  type: "n8n-nodes-base.executeWorkflow",
  version: 1.4,
  config: {
    name: "Journaliser le verdict signalé",
    parameters: {
      source: "database",
      workflowId: { __rl: true, mode: "id", value: "A_RENSEIGNER_GT_NOTIFIER" },
      workflowInputs: {
        mappingMode: "defineBelow",
        value: {
          priorite: expr("{{ $json.verdict.decision === \"BLOCK\" ? \"haute\" : \"normale\" }}"),
          titre: expr("{{ \"Groundtruth : \" + $json.verdict.decision }}"),
          message: expr("{{ ($json.verdict.reasons ?? []).join(\" | \") + ($json.verdict.decision === \"WARN\" ? \" | Consulter la file de revue.\" : \"\") }}"),
          lien: expr("{{ $json.verdict.decision === \"WARN\" ? \"http://localhost:3000/reviews\" : \"\" }}"),
          verdict: expr("{{ $json.verdict }}")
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

const result = node({
  type: "n8n-nodes-base.set",
  version: 3.4,
  config: {
    name: "Rendre l’accusé de réception",
    parameters: {
      mode: "manual",
      includeOtherFields: false,
      assignments: {
        assignments: [
          { id: "recu", name: "recu", value: true, type: "boolean" },
          { id: "journal", name: "journal", value: expr("{{ $json.data?.id ?? null }}"), type: "number" },
          {
            id: "decision",
            name: "decision",
            value: expr("{{ $(\"Identifier le verdict\").item.json.verdict.decision ?? \"\" }}"),
            type: "string"
          }
        ]
      }
    }
  },
  output: [
    { recu: true, journal: 1, decision: "BLOCK" }
  ]
});

const note = sticky("## GT — routage des verdicts\nBLOCK est prioritaire, WARN renvoie à la revue. PASS reste dans l’historique de la campagne. Avec le webhook moteur configuré, la lecture nocturne repasse ici sans émettre une seconde alerte.", [prepare, shouldNotify], { color: 4 });

export default workflow('gt-routage', 'GT — routage des verdicts')
  .add(receive)
  .to(prepare)
  .to(shouldNotify.onTrue(send.to(result)).onFalse(result))
  .add(webhook)
  .to(prepare)
  .group('Décider de la notification', [prepare, shouldNotify], { description: 'Repère les verdicts BLOCK et WARN à notifier par le canal sélectionné.' })
  .add(note);
