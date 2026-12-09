import { useSyncExternalStore } from "react";

/** Tiny "data changed" signal: bump() after a write, and pages that read useDataVersion() refetch. */
let version = 0;
const listeners = new Set<() => void>();

export const bump = () => {
  version += 1;
  listeners.forEach((l) => l());
};

export const useDataVersion = () =>
  useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => version,
  );

/** Whether the floating assistant panel is open (any component can open it). */
let assistantOpen = false;
const aListeners = new Set<() => void>();
export const setAssistantOpen = (v: boolean) => {
  assistantOpen = v;
  aListeners.forEach((l) => l());
};
export const useAssistantOpen = () =>
  useSyncExternalStore(
    (l) => {
      aListeners.add(l);
      return () => aListeners.delete(l);
    },
    () => assistantOpen,
  );
