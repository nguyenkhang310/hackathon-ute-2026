import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { AIDefenseError, aiDefense } from "./aiDefenseClient";

/** Loads remote data with loading/error state, optional polling and refetch on focus. */
export function useRemote<T>(load: (signal: AbortSignal) => Promise<T>, pollMs = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<AIDefenseError | null>(null);
  const [loading, setLoading] = useState(true);
  const loadRef = useRef(load);
  loadRef.current = load;
  const ctrlRef = useRef<AbortController | null>(null);

  const reload = useCallback(async () => {
    ctrlRef.current?.abort();
    const ctrl = new AbortController();
    ctrlRef.current = ctrl;
    setLoading(true);
    try {
      const value = await loadRef.current(ctrl.signal);
      if (!ctrl.signal.aborted) {
        setData(value);
        setError(null);
      }
    } catch (e) {
      if (!ctrl.signal.aborted)
        setError(e instanceof AIDefenseError ? e : new AIDefenseError(0, "NETWORK", "Không kết nối được máy chủ."));
    } finally {
      if (!ctrl.signal.aborted) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void reload();
    const onFocus = () => void reload();
    window.addEventListener("focus", onFocus);
    const timer = pollMs ? window.setInterval(() => document.visibilityState === "visible" && void reload(), pollMs) : 0;
    return () => {
      window.removeEventListener("focus", onFocus);
      if (timer) window.clearInterval(timer);
      ctrlRef.current?.abort();
    };
  }, [reload, pollMs]);

  return { data, error, loading, reload };
}

// ---- shared pending-proposal count (sidebar badge, overview, agents page)
let pending = 0;
const subscribers = new Set<() => void>();
const emit = () => subscribers.forEach((fn) => fn());

export async function refreshPending() {
  try {
    pending = (await aiDefense.proposals("PROPOSED")).items.length;
  } catch {
    pending = 0; // backend unreachable: no badge rather than a stale number
  }
  emit();
  window.dispatchEvent(new Event("ai-defense:changed"));
}

export function usePendingCount(poll = false) {
  useEffect(() => {
    if (!poll) return;
    void refreshPending();
    const timer = window.setInterval(() => document.visibilityState === "visible" && void refreshPending(), 15_000);
    return () => window.clearInterval(timer);
  }, [poll]);
  return useSyncExternalStore(
    (fn) => {
      subscribers.add(fn);
      return () => subscribers.delete(fn);
    },
    () => pending,
  );
}

/** Re-run a loader whenever another screen changes AI Defense state. */
export function useOnAiDefenseChange(fn: () => void) {
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => {
    const handler = () => ref.current();
    window.addEventListener("ai-defense:changed", handler);
    return () => window.removeEventListener("ai-defense:changed", handler);
  }, []);
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
/** Only real backend cases can back a proposal (preview/MOCK fixtures cannot). */
export const isLiveCaseId = (id: string) => UUID.test(id);
