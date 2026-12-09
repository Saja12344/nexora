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
