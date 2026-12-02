"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ModelBadge } from "./ModelBadge";

const LINKS = [
  { href: "/", label: "Campagnes" },
  { href: "/packs", label: "Packs" },
  { href: "/reviews", label: "Revue humaine" },
  { href: "/benchmark", label: "Banc du détecteur" },
];

export function Nav() {
  const pathname = usePathname();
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
          {LINKS.map((link) => (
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
        <ModelBadge />
      </nav>
    </header>
  );
}
