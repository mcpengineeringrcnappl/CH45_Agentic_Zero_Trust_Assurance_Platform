import { useEffect, useState } from 'react';

export interface Field { type: string; default: string | number | boolean; enum?: string[]; minimum?: number; maximum?: number; minLength?: number; maxLength?: number }
export interface Profile { chapter: number; title: string; concept: string; domain: string; policy: string; entities: string[]; personas: string[]; capabilities: {name: string; description: string; server: string}[]; servers: string[]; read_only: boolean; workflow: string; accent: string; limitations: string[]; parameter_schema: {properties: Record<string, Field>}; example_parameters: Record<string, unknown> }
export interface ContextRecord { id: string; workspace: string; subject: string; encounter: string; title: string; kind: string; version: number; data: Record<string, unknown>; source: string; observed_at: string }
export interface Evaluation { chapter: number; capability: string; allowed: boolean; summary: string; facts: Record<string, unknown>; sources: string[]; limitations: string[]; proposed_patch: Record<string, unknown> }
export interface RequestRecord { id: string; actor: string; workspace: string; record_id: string; status: string; trace_id: string; created_at: string; expires_at: string; checker: string | null; data: { context: ContextRecord; evaluations: Evaluation[]; summary: string; workflow: {name: string; version: string; nodes: string[]}; snapshot: ContextRecord; applied_version?: number; reason: string } }
export interface Capability { name: string; kind: string; description: string; input_schema?: unknown; output_schema?: unknown; annotations?: unknown; uri?: string; server: string; protocol_version: string; owner: string }

export class ApiError extends Error {
  requestId?: string;
  category: string; correlation: string; retryable: boolean;
  constructor(message: string, category = 'network', correlation = 'not-issued', retryable = true) { super(message); this.category = category; this.correlation = correlation; this.retryable = retryable; }
}
export async function api<T>(path: string, actor: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try { response = await fetch(path, {...init, headers: {'Content-Type':'application/json', Authorization:`Bearer ${actor}`, ...init.headers}, signal: init.signal ?? AbortSignal.timeout(60000)}); }
  catch (error) { if (error instanceof DOMException && error.name === 'AbortError') throw error; throw new ApiError('Service unavailable. Retry with the same command identity.'); }
  if (!response.ok) { const data = await response.json().catch(() => ({})); const failure = new ApiError(data.error?.message ?? 'Unexpected service response.', data.error?.category ?? 'http', data.error?.correlation_id ?? 'not-issued', data.error?.retryable ?? response.status >= 500); failure.requestId=data.error?.request_id; throw failure; }
  return response.json() as Promise<T>;
}
export function useRemote<T>(path: string | null, actor: string) {
  const [data, setData] = useState<T | null>(null); const [error, setError] = useState<Error | null>(null); const [loading, setLoading] = useState(Boolean(path)); const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (!path) { setData(null); setLoading(false); return; }
    const controller = new AbortController(); setData(null); setError(null); setLoading(true);
    api<T>(path, actor, {signal:controller.signal}).then(setData).catch(error => {if (!controller.signal.aborted) setError(error);}).finally(() => {if (!controller.signal.aborted) setLoading(false);});
    return () => controller.abort();
  }, [path, actor, revision]);
  return {data, error, loading, reload: () => setRevision(value => value + 1)};
}
export const query = (workspace: string) => `?workspace=${encodeURIComponent(workspace)}`;
export const newCommandKey = () => Array.from(globalThis.crypto.getRandomValues(new Uint8Array(24)),byte=>byte.toString(16).padStart(2,'0')).join('');
export const humanize = (value: string) => value.replaceAll('_', ' ').replaceAll('.', ' / ');
export const timestamp = (value: string) => new Date(value).toLocaleString(undefined, {month:'short', day:'numeric', hour:'2-digit', minute:'2-digit'});