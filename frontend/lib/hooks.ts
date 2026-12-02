"use client";
import { useCallback, useEffect, useState } from "react";
import { api } from "./api";

export function usePoll<T = any>(path: string | null, everyMs = 0): { data: T | null; error: string | null; reload: () => void } {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(() => {
    if (!path) return;
    api<T>(path).then((d) => { setData(d); setError(null); }).catch((e) => setError(String(e.message ?? e)));
  }, [path]);
  useEffect(() => {
    reload();
    if (!everyMs) return;
    const t = setInterval(reload, everyMs);
    return () => clearInterval(t);
  }, [reload, everyMs]);
  return { data, error, reload };
}

/** Broadcast "something changed" (e.g. after a pipeline run) so pollers refresh immediately. */
export const notifyChange = () => window.dispatchEvent(new Event("stockastic:changed"));

export function useOnChange(fn: () => void) {
  useEffect(() => {
    window.addEventListener("stockastic:changed", fn);
    return () => window.removeEventListener("stockastic:changed", fn);
  }, [fn]);
}
