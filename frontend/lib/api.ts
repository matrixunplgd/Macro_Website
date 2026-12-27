"use client";
import { useCallback, useEffect, useState } from "react";

export async function api<T = any>(path: string, method = "GET", body?: unknown): Promise<T> {
  const form = body instanceof FormData;
  const res = await fetch(`/api/v1${path}`, {
    method,
    headers: body && !form ? { "Content-Type": "application/json" } : undefined,
    body: form ? body : body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = data?.detail;
    throw new Error(
      typeof detail === "string" ? detail : Array.isArray(detail) ? detail.map((d) => d.msg).join(", ") : `Request failed (${res.status})`,
    );
  }
  return data as T;
}

/** Load a GET endpoint; `reload` refreshes it after a change. */
export function useApi<T = any>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    setError("");
    const load = () => api<T>(path)
      .then((d) => { if (live) { setData(d); setError(""); } })
      .catch((e) => live && setError(e.message));
    load();
    const timer = window.setInterval(load, 60_000);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [path, tick]);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data, error, reload };
}

export const fmt = (v: number | null | undefined, digits = 1) =>
  v === null || v === undefined ? "No data" : v.toFixed(digits);
export const signed = (v: number | null | undefined, digits = 1) =>
  v === null || v === undefined ? "No data" : `${v > 0 ? "+" : ""}${v.toFixed(digits)}`;
export const day = (v?: string | null) =>
  v ? new Date(v).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) : "No data";
export const stamp = (v?: string | null) =>
  v ? new Date(v).toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "UTC" }) + " UTC" : "No data";
export const pairName = (p: string) => `${p.slice(0, 3)}/${p.slice(3)}`;
