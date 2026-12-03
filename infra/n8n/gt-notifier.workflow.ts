import { workflow, node, trigger, sticky, expr } from '@n8n/workflow-sdk';

const receive = trigger({
  type: "n8n-nodes-base.executeWorkflowTrigger",
  version: 1.3,
  config: {
    name: "Recevoir la notification",
    parameters: {
      inputSource: "workflowInputs",
      workflowInputs: {
        values: [
          { name: "priorite", type: "string" },
          { name: "titre", type: "string" },
          { name: "message", type: "string" },
          { name: "lien", type: "string" },
          { name: "verdict", type: "object" }
        ]
      }
    }
  },
  output: [
    {
      priorite: "haute",
      titre: "Alerte fictive",
      message: "Retour du service fictif",
      lien: "",
      verdict: {}
    }
  ]
});

const prepare = node({
  type: "n8n-nodes-base.set",
  version: 3.4,
  config: {
    name: "Préparer la ligne d’alerte",
    parameters: {
      mode: "manual",
      includeOtherFields: false,
      assignments: {
        assignments: [
          {
            id: "decision",
            name: "decision",
            value: expr("{{ $json.verdict?.decision ?? \"\" }}"),
            type: "string"
          },
          {
            id: "priorite",
            name: "priorite",
            value: expr("{{ $json.priorite === \"haute\" ? \"haute\" : \"normale\" }}"),
            type: "string"
          },
          {
            id: "cas_critiques_regresses",
            name: "cas_critiques_regresses",
            value: expr("{{ $json.verdict?.critical_regressed ?? 0 }}"),
            type: "number"
          },
          {
            id: "cas_regresses",
            name: "cas_regresses",
            value: expr("{{ $json.verdict?.regressed ?? 0 }}"),
            type: "number"
          },
          {
            id: "liste_cas",
            name: "liste_cas",
            value: expr("{{ ($json.verdict?.cases ?? []).filter(c => c.status === \"regressed\").map(c => (c.critical ? \"[CRITIQUE] \" : \"\") + c.case_id).join(\", \") }}"),
            type: "string"
          },
          {
            id: "message",
            name: "message",
            value: expr("{{ [$json.titre, $json.message, $json.lien].filter(Boolean).join(\" | \") }}"),
            type: "string"
          },
          { id: "recu_le", name: "recu_le", value: expr("{{ $now.toISO() }}"), type: "string" }
        ]
      }
    }
  },
  output: [
    {
      decision: "BLOCK",
      priorite: "haute",
      cas_critiques_regresses: 1,
      cas_regresses: 1,
      liste_cas: "cas-fictif",
      message: "Groundtruth",
      recu_le: "2026-12-03T02:05:00+01:00"
    }
  ]
});

const insert = node({
  type: "n8n-nodes-base.dataTable",
  version: 1.1,
  config: {
    name: "Inscrire l’alerte",
    parameters: {
      resource: "row",
      operation: "insert",
      dataTableId: { __rl: true, mode: "name", value: "Groundtruth — alertes" },
      columns: {
        mappingMode: "defineBelow",
        value: {
          decision: expr("{{ $json.decision }}"),
          priorite: expr("{{ $json.priorite }}"),
          cas_critiques_regresses: expr("{{ $json.cas_critiques_regresses }}"),
          cas_regresses: expr("{{ $json.cas_regresses }}"),
          liste_cas: expr("{{ $json.liste_cas }}"),
          message: expr("{{ $json.message }}"),
          recu_le: expr("{{ $json.recu_le }}")
        },
        schema: [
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
            id: "priorite",
            displayName: "priorite",
            required: false,
            defaultMatch: false,
            display: true,
            type: "string",
            canBeUsedToMatch: true
          },
          {
            id: "cas_critiques_regresses",
            displayName: "cas_critiques_regresses",
            required: false,
            defaultMatch: false,
            display: true,
            type: "number",
            canBeUsedToMatch: true
          },
          {
            id: "cas_regresses",
            displayName: "cas_regresses",
            required: false,
            defaultMatch: false,
            display: true,
            type: "number",
            canBeUsedToMatch: true
          },
          {
            id: "liste_cas",
            displayName: "liste_cas",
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
            id: "recu_le",
            displayName: "recu_le",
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
      decision: "BLOCK",
      priorite: "haute",
      cas_critiques_regresses: 1,
      cas_regresses: 1,
      liste_cas: "cas-fictif",
      message: "Groundtruth",
      recu_le: "2026-12-03T02:05:00+01:00"
    }
  ]
});

const channel = node({
  type: "n8n-nodes-base.noOp",
  version: 1,
  config: { name: "Relayer sur le canal externe", disabled: true },
  output: [
    { id: 1 }
  ]
});

const result = node({
  type: "n8n-nodes-base.set",
  version: 3.4,
  config: {
    name: "Confirmer la journalisation",
    parameters: {
      mode: "manual",
      includeOtherFields: false,
      assignments: {
        assignments: [
          { id: "success", name: "success", value: true, type: "boolean" },
          {
            id: "data",
            name: "data",
            value: expr("{{ ({ id: $(\"Inscrire l’alerte\").item.json.id }) }}"),
            type: "object"
          }
        ]
      }
    }
  },
  output: [
    { success: true, data: { id: 1 } }
  ]
});

const note = sticky("## GT — notifier\nL’alerte est conservée dans n8n. Le relais externe est désactivé. Remplacer ce nœud lorsqu’un canal local ou un compte sera configuré.", [prepare, insert], { color: 4 });

export default workflow('gt-notifier', 'GT — notifier')
  .add(receive)
  .to(prepare)
  .to(insert)
  .to(channel)
  .to(result)
  .group('Journal des alertes', [prepare, insert], { description: 'Prépare et écrit la notification dans la table locale.' })
  .add(note);
