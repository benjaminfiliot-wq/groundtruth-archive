import { useSyncExternalStore } from "react";

/** État global minimal « mode démo » : vrai dès qu'un appel d'API a basculé sur les données fictives. */
let demo = false;
const listeners = new Set<() => void>();

export function setDemoMode(value: boolean): void {
  if (demo === value) return;
  demo = value;
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useDemoMode(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => demo,
    () => false,
  );
}
