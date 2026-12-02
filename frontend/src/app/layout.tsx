import type { Metadata } from "next";
import type { ReactNode } from "react";
import { DemoBanner } from "@/components/DemoBanner";
import { Nav } from "@/components/Nav";
import "./globals.css";

export const metadata: Metadata = {
  title: "Groundtruth — détection de régressions IA",
  description:
    "Tableau de bord de Groundtruth : campagnes de tests, verdicts PASS/WARN/BLOCK, revue humaine et banc du détecteur.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="fr">
      <body className="min-h-screen font-sans antialiased">
        <Nav />
        <DemoBanner />
        <main className="mx-auto w-full max-w-6xl px-4 py-8">{children}</main>
        <footer className="mx-auto max-w-6xl px-4 pb-10 text-xs text-slate-500">
          Groundtruth — tests de régression pour l&apos;IA, en local. Démonstration officielle : K2 Horizon en local via Ollama. Données entièrement fictives.
        </footer>
      </body>
    </html>
  );
}
