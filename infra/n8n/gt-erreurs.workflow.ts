import { workflow, node, trigger, sticky, expr } from '@n8n/workflow-sdk';

const error = trigger({
  type: "n8n-nodes-base.errorTrigger",
  version: 1,
  config: { name: "Recevoir une erreur n8n" },
  output: [
    {
      workflow: { name: "GT — exemple fictif" },
      execution: { id: "1", error: { message: "Erreur fictive" } }
    }
  ]
});

const replay = trigger({
  type: "n8n-nodes-base.executeWorkflowTrigger",
  version: 1.3,
  config: {
    name: "Recevoir une erreur fictive",
    parameters: {
      inputSource: "workflowInputs",
      workflowInputs: {
        values: [
          { name: "event", type: "object" }
        ]
      }
    }
  },
  output: [
    {
      event: { workflow: { name: "GT — exemple fictif" }, trigger: { error: { message: "Erreur fictive" } } }
    }
  ]
});

const prepare = node({
  type: "n8n-nodes-base.set",
  version: 3.4,
  config: {
    name: "Résumer l’erreur n8n",
    parameters: {
      mode: "manual",
      includeOtherFields: false,
      assignments: {
        assignments: [
          {
            id: "workflow",
            name: "workflow",
            value: expr("{{ ($json.event ?? $json).workflow?.name ?? \"Workflow inconnu\" }}"),
            type: "string"
          },
          {
            id: "execution",
            name: "execution",
            value: expr("{{ String(($json.event ?? $json).execution?.id ?? \"\") }}"),
            type: "string"
          },
          {
            id: "node",
            name: "node",
            value: expr("{{ ($json.event ?? $json).execution?.lastNodeExecuted ?? ($json.event ?? $json).trigger?.error?.node?.name ?? \"\" }}"),
            type: "string"
          }
        ]
      }
    }
  },
  output: [
    { workflow: "GT — exemple fictif", execution: "1", node: "Lire l’API" }
  ]
});

const safe = node({
  type: "n8n-nodes-base.filter",
  version: 2.2,
  config: {
    name: "Écarter les erreurs du journal ?",
    parameters: {
      conditions: {
        options: { caseSensitive: true, leftValue: "", typeValidation: "strict" },
        conditions: [
          {
            leftValue: expr("{{ ![\"GT — erreurs\",\"GT — notifier\"].includes($json.workflow) }}"),
            operator: { type: "boolean", operation: "true", singleValue: true }
          }
        ],
        combinator: "and"
      }
    }
  },
  output: [
    { workflow: "GT — exemple fictif", execution: "1" }
  ]
});

// Sous-workflow « GT — notifier » : remplacer l’identifiant avant publication.

const send = node({
  type: "n8n-nodes-base.executeWorkflow",
  version: 1.4,
  config: {
    name: "Journaliser l’échec n8n",
    parameters: {
      source: "database",
      workflowId: { __rl: true, mode: "id", value: "A_RENSEIGNER_GT_NOTIFIER" },
      workflowInputs: {
        mappingMode: "defineBelow",
        value: {
          priorite: "haute",
          titre: "Échec d’une exécution n8n",
          message: expr("{{ [$json.workflow, $json.node, $json.execution ? \"exécution \" + $json.execution : null].filter(Boolean).join(\" | \") }}"),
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

const note = sticky("## GT — erreurs\nJournalise les erreurs automatiques. Rejouer un objet fictif sur l’entrée de sous-workflow pour tester. Le détail de l’erreur reste dans les exécutions n8n.", [prepare, safe], { color: 4 });

export default workflow('gt-erreurs', 'GT — erreurs')
  .add(error)
  .to(prepare)
  .to(safe)
  .to(send)
  .add(replay)
  .to(prepare)
  .group('Préparer le signalement', [prepare, safe], { description: 'Garde les métadonnées utiles et évite les boucles sur le journal.' })
  .add(note);
