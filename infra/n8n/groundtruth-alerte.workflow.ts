// Workflow n8n « Groundtruth — alerte de régression » (SDK n8n).
// Recréer : outil MCP n8n validate_workflow puis create_workflow_from_code avec ce fichier.
import { workflow, node, trigger, sticky, ifElse, expr } from '@n8n/workflow-sdk';

const recevoir = trigger({
  type: 'n8n-nodes-base.webhook',
  version: 2.2,
  config: {
    name: 'Recevoir le verdict Groundtruth',
    parameters: { httpMethod: 'POST', path: 'groundtruth-alerte', responseMode: 'responseNode' }
  }
});

const formater = node({
  type: 'n8n-nodes-base.set',
  version: 3.4,
  config: {
    name: "Formater l'alerte",
    parameters: {
      mode: 'manual',
      includeOtherFields: false,
      assignments: {
        assignments: [
          { id: 'decision', name: 'decision', value: expr('{{ $json.body.decision }}'), type: 'string' },
          { id: 'critiques', name: 'cas_critiques_regresses', value: expr('{{ $json.body.critical_regressed || 0 }}'), type: 'number' },
          { id: 'regresses', name: 'cas_regresses', value: expr('{{ $json.body.regressed || 0 }}'), type: 'number' },
          { id: 'cas', name: 'liste_cas', value: expr("{{ ($json.body.cases || []).filter(c => c.status === 'regressed').map(c => (c.critical ? '[CRITIQUE] ' : '') + c.case_id).join(', ') }}"), type: 'string' },
          { id: 'message', name: 'message', value: expr("{{ 'Groundtruth : ' + $json.body.decision + ' | réussite ' + Math.round(($json.body.baseline_pass_rate || 0) * 100) + ' % -> ' + Math.round(($json.body.candidate_pass_rate || 0) * 100) + ' % | p = ' + ($json.body.p_value ?? 'n/a') + ' | ' + ($json.body.reasons || []).join(' ; ') }}"), type: 'string' },
          { id: 'recu', name: 'recu_le', value: expr('{{ $now.toISO() }}'), type: 'string' }
        ]
      }
    }
  }
});

const bloquant = ifElse({
  version: 2.2,
  config: {
    name: 'Changement bloqué ?',
    parameters: {
      conditions: {
        options: { caseSensitive: true, leftValue: '', typeValidation: 'strict' },
        conditions: [{ leftValue: expr('{{ $json.decision }}'), operator: { type: 'string', operation: 'equals' }, rightValue: 'BLOCK' }],
        combinator: 'and'
      }
    }
  }
});

const repondreBlock = node({
  type: 'n8n-nodes-base.respondToWebhook',
  version: 1.5,
  config: {
    name: 'Accuser réception (BLOCK, priorité haute)',
    parameters: {
      respondWith: 'json',
      responseBody: expr("{{ JSON.stringify({ recu: true, priorite: 'haute', message: $json.message, cas: $json.liste_cas }) }}")
    }
  }
});

const repondreWarn = node({
  type: 'n8n-nodes-base.respondToWebhook',
  version: 1.5,
  config: {
    name: 'Accuser réception (WARN)',
    parameters: {
      respondWith: 'json',
      responseBody: expr("{{ JSON.stringify({ recu: true, priorite: 'normale', message: $json.message, cas: $json.liste_cas }) }}")
    }
  }
});

const note = sticky('## Alerte Groundtruth\nLe moteur poste son verdict (WARN ou BLOCK) ici via GROUNDTRUTH_WEBHOOKS.\n\nBrancher le canal voulu (Telegram, Slack, e-mail) sur chaque branche, avant l\'accusé de réception. Données fictives uniquement.', [recevoir, formater, bloquant], { color: 4 });

export default workflow('groundtruth-alerte', 'Groundtruth — alerte de régression')
  .add(recevoir)
  .to(formater)
  .to(bloquant.onTrue(repondreBlock).onFalse(repondreWarn))
  .add(note);
