import Link from "next/link";
import { notFound } from "next/navigation";
import { Card, PageHeader } from "@/components/ui";
import { demoModeEnabled } from "@/lib/api";
import { juryModeEnabled } from "@/lib/jury";
import { featuredRunId } from "@/lib/demo";

const campaign = `/runs/${featuredRunId}`;
const audit = "/demo/AUDIT.txt";
const measurements = "/demo/BENCHMARKS.txt";
const workflows = "/demo/N8N.txt";

const steps = [
  ["Déclencher", "Une PR, le tableau de bord, la CLI ou n8n soumettent une comparaison. FastAPI met les campagnes en file et déduplique les demandes."],
  ["Rejouer les cas", "Le moteur associe un pack à deux versions de la cible. Ollama exécute K2 Horizon 0.9B sur le mini-PC ASUS. Le fournisseur stub sert aux tests déterministes."],
  ["Décider", "Les contrôles évaluent chaque sortie. Le moteur compare les résultats appariés avec McNemar et applique les seuils du pack. Une régression critique peut déclencher BLOCK à elle seule."],
  ["Expliquer et agir", "Le tableau de bord affiche les sorties et les écarts. L’analyste examine les changements, le rapport conserve le verdict et n8n route les alertes et les demandes de revue."],
];

const layers = [
  {
    name: "Interface · Next.js", state: "Vérifiée",
    proof: "Tableau de bord servi par Caddy en HTTPS. 111 tests frontend, TypeScript, lint et build réussis.",
    label: "Explorer les campagnes", href: "/",
  },
  {
    name: "API · FastAPI", state: "Vérifiée",
    proof: "File persistante, reprise après interruption et idempotence. L’audit compte 304 tests hors Ollama et un passage séparé de 312 tests avec Postgres. Le relais refuse une origine étrangère avec HTTP 403.",
    label: "Lire l’audit de l’API", href: audit,
  },
  {
    name: "Garde-fou · règles et Qwen3", state: "Qualifié sur le jeu testé",
    proof: "Précision et rappel de 100 % sur 16 entrées et 32 sorties fictives en validation. Les alertes enregistrées figurent dans le rapport de campagne.",
    label: "Voir les alertes enregistrées", href: `/demo${campaign}/report.md`,
  },
  {
    name: "Juge · K2 Horizon 0.9B", state: "Provisoire",
    proof: "Après 39 couples configuration-seuil testés, le finaliste obtient 83,3 % de précision et de rappel au seuil 3, sous le minimum de 85 %. Le seuil effectif des packs reste 3,5. Revue humaine obligatoire.",
    label: "Ouvrir la file de revue", href: "/reviews",
  },
  {
    name: "Analyste, concepteur et rapporteur", state: "Vérifiés avec revue",
    proof: "Le diff de consigne est visible dans l’analyse enregistrée et le rapport Markdown est disponible. Le banc documente des cas proposés par K2 et des erreurs d’étiquetage. La file de propositions est vide dans l’instantané.",
    label: "Lire l’analyse enregistrée", href: campaign,
    extra: { label: "Essais du concepteur", href: measurements },
  },
  {
    name: "Embeddings et recherche · Qwen3, pgvector et Qdrant", state: "Vérifiés",
    proof: "Qwen3-Embedding 0.6B occupe 0,88 Go au contexte 2 048. La recherche combine BM25 et vecteurs. En validation, l’hybride et les vecteurs seuls atteignent chacun 0,926 de nDCG@10.",
    label: "Lire le banc de recherche", href: measurements,
  },
  {
    name: "Évaluation · McNemar et verdicts", state: "Vérifiée",
    proof: "Le BLOCK support-rag du 4 décembre fait passer le taux de réussite de 80 % à 70 %. Les deux cas critiques régressés sont archive et hors-ligne. Le banc stub a détecté 10 régressions sur 10.",
    label: "Examiner le BLOCK et les sorties", href: campaign,
  },
  {
    name: "Données · packs versionnés", state: "Auditées",
    proof: "Quatre packs, 131 cas fictifs et trois cibles. L’audit a relevé zéro donnée personnelle, zéro doublon et zéro fuite entre calibration et validation.",
    label: "Consulter les quatre packs", href: "/packs",
  },
  {
    name: "Cache · Warmstart et embeddings", state: "Vérifié",
    proof: "Sur support-rag, 80,6 s à froid et 3,5 s à chaud avec des résultats identiques. Une modification du prompt ou d’une entrée invalide la réutilisation.",
    label: "Lire le protocole du cache", href: measurements,
  },
  {
    name: "Orchestration · n8n et Assistant", state: "Bascule en cours",
    proof: "Neuf workflows GT actifs dans l’audit, dix définitions dans le dépôt. Campagnes planifiées, routage PASS/WARN/BLOCK, revues, surveillance, reprise et assistant en lecture seule ont des preuves d’exécution. Le raccordement complet à l’API de production reste à confirmer.",
    label: "Lire les preuves n8n", href: workflows,
    extra: { label: "Voir l’état de la file à l’export", href: "/orchestration" },
  },
  {
    name: "Suivi · OpenTelemetry, Prometheus, Grafana, Langfuse et Kuma", state: "Partiellement vérifié",
    proof: "Prometheus et Grafana sont vérifiés sur la pile locale. Des traces K2 ont été observées dans Langfuse sur une pile séparée. Les sondes étaient joignables depuis Kuma, dont l’instance n’était pas initialisée à l’audit.",
    label: "Lire l’audit du suivi", href: audit,
  },
  {
    name: "Déploiement et sécurité · Docker Compose, Caddy et Restic", state: "Vérifiés sur le socle",
    proof: "Huit services sur la pile locale, HTTPS via Caddy, secrets hors dépôt et restauration Restic vérifiée. Le scan du socle déployé n’a remonté aucune alerte. L’extra Ragas, utilisé hors ligne, garde un avis de sécurité distinct.",
    label: "Lire le périmètre des vérifications", href: audit,
  },
  {
    name: "CI et Terraform", state: "Vérifiés",
    proof: "GitHub Actions exerce le backend en stub, le build Next.js, Chromium, les profils Compose, la restauration et la porte de régression. Terraform local et OCI sont versionnés. Format, validation et plan local ont été vérifiés.",
    label: "Lire l’audit de la CI et de l’infrastructure", href: audit,
  },
];

const proofLink = "font-medium text-blue-800 underline underline-offset-2";

function ProofLink({ href, label }: { href: string; label: string }) {
  if (href.startsWith("/demo/")) return <a href={href} className={proofLink}>{label}</a>;
  return <Link href={href} className={proofLink}>{label}</Link>;
}

export default function ArchitecturePage() {
  if (!demoModeEnabled() && !juryModeEnabled()) notFound();

  return (
    <div className="space-y-8">
      <PageHeader
        title="Architecture et preuves"
        subtitle="Du changement de prompt au verdict. État de Groundtruth sur le mini-PC ASUS au 4 décembre 2026."
        actions={<Link href={campaign} className={proofLink}>Ouvrir la campagne BLOCK</Link>}
      />

      <section aria-labelledby="flux">
        <h2 id="flux" className="mb-3 text-lg font-semibold">Le parcours d’une campagne</h2>
        <ol className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          {steps.map(([title, detail], index) => (
            <li key={title} className="rounded-lg border border-slate-200 bg-white p-4">
              <h3 className="font-semibold"><span className="mr-2 text-blue-800">{index + 1}.</span>{title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-700">{detail}</p>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="environnements" className="grid gap-3 md:grid-cols-2">
        <Card className="p-5">
          <h2 id="environnements" className="font-semibold">Sur le mini-PC ASUS</h2>
          <p className="mt-2 text-sm leading-relaxed text-slate-700">
            Caddy sert le tableau de bord et l’API. Postgres conserve les campagnes et fournit pgvector.
            Qdrant héberge les index vectoriels dédiés. LangGraph organise les agents sur Ollama,
            qui sert K2 Horizon et Qwen3-Embedding. OpenTelemetry transmet les métriques et les traces
            aux services de suivi configurés.
          </p>
        </Card>
        <Card className="p-5">
          <h2 className="font-semibold">Dans la démo web</h2>
          <p className="mt-2 text-sm leading-relaxed text-slate-700">
            Next.js lit un instantané exporté de l’API locale. Le jury peut examiner les campagnes,
            les sorties, les rapports et les preuves d’audit. Les exécutions, la recherche hybride et
            les validations de revue s’effectuent sur le mini-PC.
          </p>
        </Card>
      </section>

      <section aria-labelledby="briques">
        <h2 id="briques" className="mb-3 text-lg font-semibold">État et preuves par brique</h2>
        <ul className="overflow-hidden rounded-lg border border-slate-200 bg-white">
          {layers.map(({ name, state, proof, href, label, extra }) => (
            <li key={name} className="grid gap-3 border-b border-slate-200 p-4 last:border-b-0 md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
              <div>
                <h3 className="font-semibold">{name}</h3>
                <p className="mt-1 text-sm font-medium text-slate-600">{state}</p>
              </div>
              <div className="space-y-1 text-sm leading-relaxed text-slate-700">
                <p>{proof}</p>
                <div className="flex flex-wrap gap-x-4 gap-y-1">
                  <ProofLink href={href} label={label} />
                  {extra && <ProofLink href={extra.href} label={extra.label} />}
                </div>
              </div>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
