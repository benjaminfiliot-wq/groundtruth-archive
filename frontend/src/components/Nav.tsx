"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { api, demoModeEnabled } from "@/lib/api";
import { grafanaUrl } from "@/lib/links";
import { juryModeEnabled } from "@/lib/jury";
import { ModelBadge } from "./ModelBadge";

const LINKS = [
  { href: "/", label: "Campagnes" },
  { href: "/packs", label: "Packs" },
  { href: "/reviews", label: "Revue humaine" },
  { href: "/benchmark", label: "Banc du détecteur" },
  { href: "/search", label: "Recherche" },
  { href: "/k2", label: "K2 Horizon" },
  { href: "/orchestration", label: "Orchestration" },
];

export function Nav() {
  const pathname = usePathname();
  const jury = juryModeEnabled();
  const links = jury
    ? [...LINKS.slice(0, 1), { href: "/demo", label: "Replay K2" }, { href: "/architecture", label: "Architecture" }]
    : demoModeEnabled() ? [{ href: "/demo", label: "Playground" }, ...LINKS, { href: "/architecture", label: "Architecture" }] : LINKS;
  const isActive = (href: string) =>
    href === "/" ? pathname === "/" || pathname.startsWith("/runs") : pathname.startsWith(href);

  return (
    <header className="border-b border-slate-200 bg-white">
      <nav
        aria-label="Navigation principale"
        className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3"
      >
        <Link href="/" className="text-lg font-semibold tracking-tight text-slate-900">
          Groundtruth
        </Link>
        <ul className="flex flex-wrap gap-1 text-sm">
          {links.map((link) => (
            <li key={link.href}>
              <Link
                href={link.href}
                aria-current={isActive(link.href) ? "page" : undefined}
                className={`rounded-md px-3 py-1.5 ${
                  isActive(link.href)
                    ? "bg-slate-900 text-white"
                    : "text-slate-700 hover:bg-slate-100"
                }`}
              >
                {link.label}
              </Link>
            </li>
          ))}
        </ul>
        {!demoModeEnabled() && !jury && <ul aria-label="Suivi" className="flex gap-3 text-sm text-slate-600">
          <ExternalLink href={grafanaUrl()} label="Grafana" />
          <ExternalLink href={api.metricsUrl()} label="Métriques" />
        </ul>}
        {!jury && <ModelBadge />}
      </nav>
    </header>
  );
}

function ExternalLink({ href, label }: { href: string; label: string }) {
  return (
    <li>
      <a href={href} target="_blank" rel="noreferrer" className="hover:text-slate-900 hover:underline">
        {label} <span aria-hidden="true">↗</span>
        <span className="sr-only"> (nouvel onglet)</span>
      </a>
    </li>
  );
}
