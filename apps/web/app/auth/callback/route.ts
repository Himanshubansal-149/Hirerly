import { NextResponse, type NextRequest } from "next/server";

import { safeNext } from "@/lib/safe-next";
import { createSupabaseServer } from "@/lib/supabase/server";

/** Target of the email-confirmation link: turns the one-time code into a session cookie. */
export async function GET(request: NextRequest) {
  const url = new URL(request.url);
  const code = url.searchParams.get("code");
  const next = safeNext(url.searchParams.get("next"));

  if (code) {
    const supabase = await createSupabaseServer();
    const { error } = await supabase.auth.exchangeCodeForSession(code);
    if (!error) return NextResponse.redirect(new URL(next, url.origin));
  }
  // The link was opened on another device or browser, or it expired. The email is usually
  // confirmed anyway, so ask the user to sign in.
  return NextResponse.redirect(new URL("/login?notice=confirm", url.origin));
}
