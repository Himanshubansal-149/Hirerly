"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Button, buttonVariants } from "@/components/ui/button";
import { ApiError, api } from "@/lib/api";
import { getSupabase } from "@/lib/supabase/client";
import type { Me, Page, StudentApplication } from "@/lib/types";

type State =
  | { kind: "loading" }
  | { kind: "signed_out" }
  | { kind: "not_student"; role: string | null }
  | { kind: "can_apply" }
  | { kind: "applied" }
  | { kind: "needs_resume" };

/** Apply button that adapts to who is looking at the job. */
export function ApplyButton({ jobId }: { jobId: string }) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const set = (s: State) => active && setState(s);
    getSupabase()
      .auth.getSession()
      .then(async ({ data }) => {
        if (!data.session) return set({ kind: "signed_out" });
        const me = await api<Me>("/me");
        if (me.role !== "student") return set({ kind: "not_student", role: me.role });
        const apps = await api<Page<StudentApplication>>("/students/me/applications?limit=100");
        set(
          apps.items.some((a) => a.job_id === jobId) ? { kind: "applied" } : { kind: "can_apply" },
        );
      })
      .catch(() => set({ kind: "can_apply" }));
    return () => {
      active = false;
    };
  }, [jobId]);

  async function onApply() {
    setBusy(true);
    setError(null);
    try {
      await api(`/jobs/${jobId}/apply`, { method: "POST" });
      setState({ kind: "applied" });
    } catch (e) {
      if (e instanceof ApiError && e.code === "already_applied") setState({ kind: "applied" });
      else if (
        e instanceof ApiError &&
        (e.code === "resume_required" || e.code === "profile_required")
      )
        setState({ kind: "needs_resume" });
      else setError(e instanceof Error ? e.message : "Could not apply.");
    } finally {
      setBusy(false);
    }
  }

  const login = `/login?next=${encodeURIComponent(`/jobs/${jobId}`)}`;
  switch (state.kind) {
    case "loading":
      return (
        <Button size="lg" disabled>
          Apply
        </Button>
      );
    case "signed_out":
      return (
        <div className="flex flex-wrap items-center gap-3">
          <Link href={login} className={buttonVariants({ size: "lg" })}>
            Sign in to apply
          </Link>
          <Link href="/signup" className="text-sm underline">
            New here? Create a free account
          </Link>
        </div>
      );
    case "not_student":
      return (
        <p className="text-sm text-muted-foreground">
          {state.role ? (
            "Only student accounts can apply."
          ) : (
            <>
              Finish{" "}
              <Link href="/onboarding" className="underline">
                setting up your account
              </Link>{" "}
              as a student to apply.
            </>
          )}
        </p>
      );
    case "applied":
      return (
        <p className="text-sm">
          ✓ You have applied. Track it in{" "}
          <Link href="/student/applications" className="underline">
            My applications
          </Link>
          .
        </p>
      );
    case "needs_resume":
      return (
        <p className="text-sm">
          Complete your{" "}
          <Link href="/student" className="underline">
            profile and upload your resume
          </Link>{" "}
          to apply.
        </p>
      );
    default:
      return (
        <div className="grid gap-2">
          <Button size="lg" className="justify-self-start" disabled={busy} onClick={onApply}>
            {busy ? "Applying…" : "Apply now"}
          </Button>
          {error && <p className="text-sm text-destructive">{error}</p>}
        </div>
      );
  }
}
