"use client";

import { createBrowserClient } from "@supabase/ssr";
import type { SupabaseClient } from "@supabase/supabase-js";

import { SUPABASE_ANON_KEY, SUPABASE_URL, assertSupabaseConfigured } from "@/lib/env";

let client: SupabaseClient | undefined;

/** Browser Supabase client (one per tab). Created lazily so builds work without env vars. */
export function getSupabase(): SupabaseClient {
  if (!client) {
    assertSupabaseConfigured();
    client = createBrowserClient(SUPABASE_URL, SUPABASE_ANON_KEY);
  }
  return client;
}
