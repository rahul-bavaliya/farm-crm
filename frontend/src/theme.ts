import { useSyncExternalStore } from "react";

export type Mode = "light" | "dark" | "system";
const KEY = "theme";
const system = matchMedia("(prefers-color-scheme: dark)");
const listeners = new Set<() => void>();
const stored = (): Mode => { const v = localStorage.getItem(KEY); return v === "light" || v === "dark" ? v : "system"; };
let mode = stored();

/** index.html sets the same attribute before the first paint. */
function apply() {
  document.documentElement.dataset.theme = mode === "system" ? (system.matches ? "dark" : "light") : mode;
  listeners.forEach((f) => f());
}
system.addEventListener("change", apply);
addEventListener("storage", (e) => { if (e.key === KEY) { mode = stored(); apply(); } });

export function setMode(next: Mode) {
  mode = next;
  if (next === "system") localStorage.removeItem(KEY); else localStorage.setItem(KEY, next);
  apply();
}
const subscribe = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f); }; };
export const useMode = () => useSyncExternalStore(subscribe, () => mode);
export const useDark = () => useSyncExternalStore(subscribe, () => document.documentElement.dataset.theme === "dark");
