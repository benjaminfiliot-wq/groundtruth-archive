import { workflow, node, trigger, sticky, expr, ifElse } from '@n8n/workflow-sdk';

const hourly = trigger({
  type: "n8n-nodes-base.scheduleTrigger",
  version: 1.4,
  config: {
    name: "Déclencher la revue horaire",
    parameters: {
      rule: {
        interval: [
          { field: "hours", hoursInterval: 1 }
        ]
      }
    }
  },
  output: [
    {}
  ]
});

const form = trigger({
  type: "n8n-nodes-base.formTrigger",
  version: 2.6,
  config: {
    name: "Recevoir la revue rapide",
    parameters: {
      formTitle: "Revue rapide",
      responseMode: "lastNode",
      includeUserInOutput: false,
      options: { path: "groundtruth-revue-rapide", formSubmittedText: "Revue enregistrée." },
      formFields: {
        values: [
          { fieldLabel: "Campagne", fieldName: "run_id", fieldType: "text", requiredField: true },
          { fieldLabel: "Cas", fieldName: "case_id", fieldType: "text", requiredField: true },
          {
            fieldLabel: "Verdict",
            fieldName: "label",
            fieldType: "dropdown",
            requiredField: true,
            fieldOptions: {
              values: [
                { option: "OK" },
                { option: "KO" }
              ]
            }
          },
          { fieldLabel: "Note", fieldName: "note", fieldType: "textarea" }
        ]
      }
    }
  },
  output: [
    { run_id: "run-fictif", case_id: "cas-fictif", label: "KO", note: "Exemple fictif" }
  ]
});

// Sous-workflow « GT — API » : remplacer l’identifiant avant publication.

const read = node({
  type: "n8n-nodes-base.executeWorkflow",
  version: 1.4,
  config: {
    name: "Lire la file de revue",
    parameters: {
      source: "database",
      workflowId: { __rl: true, mode: "id", value: "A_RENSEIGNER_GT_API" },
      workflowInputs: {
        mappingMode: "defineBelow",
        value: { method: "GET", path: "/reviews/queue?limit=100", body: expr("{{ ({}) }}") },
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
      data: [
        { run_id: "run-fictif", case_id: "cas-fictif" }
      ],
      error: null
    }
  ]
});

const pending = node({
  type: "n8n-nodes-base.filter",
  version: 2.2,
  config: {
    name: "Des revues sont-elles en attente ?",
    parameters: {
      conditions: {
        options: { caseSensitive: true, leftValue: "", typeValidation: "strict" },
        conditions: [
          {
            leftValue: expr("{{ Array.isArray($json.data) && $json.data.length > 0 }}"),
            operator: { type: "boolean", operation: "true", singleValue: true }
          }
        ],
        combinator: "and"
      }
    }
  },
  output: [
    {
      ok: true,
      data: [
        { run_id: "run-fictif" }
      ]
    }
  ]
});

// Sous-workflow « GT — notifier » : remplacer l’identifiant avant publication.

const remind = node({
  type: "n8n-nodes-base.executeWorkflow",
  version: 1.4,
  config: {
    name: "Rappeler les revues à traiter",
    parameters: {
      source: "database",
      workflowId: { __rl: true, mode: "id", value: "A_RENSEIGNER_GT_NOTIFIER" },
      workflowInputs: {
        mappingMode: "defineBelow",
        value: {
          priorite: "normale",
          titre: "Revue humaine Groundtruth",
          message: expr("{{ $json.data.length + ($json.data.length === 100 ? \"+\" : \"\") + \" cas à revoir.\" }}"),
          lien: "http://localhost:3000/reviews",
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

// Sous-workflow « GT — API » : remplacer l’identifiant avant publication.

const save = node({
  type: "n8n-nodes-base.executeWorkflow",
  version: 1.4,
  config: {
    name: "Enregistrer la revue",
    parameters: {
      source: "database",
      workflowId: { __rl: true, mode: "id", value: "A_RENSEIGNER_GT_API" },
      workflowInputs: {
        mappingMode: "defineBelow",
        value: {
          method: "POST",
          path: "/reviews",
          body: expr("{{ ({ run_id: String($json.run_id ?? $json.Campagne ?? \"\").trim(), case_id: String($json.case_id ?? $json.Cas ?? \"\").trim(), label: String($json.label ?? $json.Verdict ?? \"\").toLowerCase(), note: $json.note ?? $json.Note ?? \"\" }) }}")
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
    { ok: true, status: 200, data: { id: 1 }, error: null }
  ]
});

const readOk = ifElse({
  version: 2.2,
  config: {
    name: "La file est-elle accessible ?",
    parameters: {
      conditions: {
        options: { caseSensitive: true, leftValue: "", typeValidation: "strict" },
        conditions: [
          {
            leftValue: expr("{{ $json.ok }}"),
            operator: { type: "boolean", operation: "true", singleValue: true }
          }
        ],
        combinator: "and"
      }
    }
  },
  output: [
    { ok: true, data: [] }
  ]
});

const saved = ifElse({
  version: 2.2,
  config: {
    name: "La revue est-elle enregistrée ?",
    parameters: {
      conditions: {
        options: { caseSensitive: true, leftValue: "", typeValidation: "strict" },
        conditions: [
          {
            leftValue: expr("{{ $json.ok }}"),
            operator: { type: "boolean", operation: "true", singleValue: true }
          }
        ],
        combinator: "and"
      }
    }
  },
  output: [
    { ok: true, data: { id: 1 } }
  ]
});

const fail = node({
  type: "n8n-nodes-base.stopAndError",
  version: 1,
  config: {
    name: "Signaler l’échec de la requête",
    parameters: { errorMessage: expr("{{ \"Revue Groundtruth : \" + ($json.error ?? \"échec de la requête\") }}") }
  },
  output: [
    {}
  ]
});

const note = sticky("## GT — revue humaine\nToutes les heures, rappelle les revues pendantes. Le formulaire attend le résultat de POST /reviews avant de confirmer l’enregistrement.", [read, readOk], { color: 4 });

export default workflow('gt-revue-humaine', 'GT — revue humaine')
  .add(hourly)
  .to(read)
  .to(readOk.onTrue(pending.to(remind)).onFalse(fail))
  .add(form)
  .to(save)
  .to(saved.onFalse(fail))
  .group('Lire la file de revue', [read, readOk], { description: 'Vérifie la file avec une lecture de 100 cas au maximum.' })
  .group('Enregistrer une revue', [save, saved], { description: 'Transmet OK ou KO à l’API et vérifie son accusé de réception.' })
  .add(note);
