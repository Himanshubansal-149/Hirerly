import "server-only";

import type { Page } from "@/lib/types";

/** Base URL for server-side calls to the API (server components, metadata). */
const SERVER_API_URL =
  process.env.API_URL_INTERNAL ?? process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class PublicApiError extends Error {
  constructor(public readonly status: number) {
    super(`API ${status}`);
  }
}

/**
 * Unauthenticated GET for public data. The API may be waking up on a free tier, so allow
 * up to 30 seconds before giving up.
 */
export async function publicGet<T>(path: string): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${SERVER_API_URL}/api/v1${path}`, { signal: AbortSignal.timeout(30_000) });
  } catch {
    throw new PublicApiError(0);
  }
  if (!res.ok) throw new PublicApiError(res.status);
  return (await res.json()) as T;
}

export type { Page };
