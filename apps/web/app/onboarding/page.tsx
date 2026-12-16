"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ErrorBox, Loading, PageContainer } from "@/components/page-state";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, errorMessage } from "@/lib/api";
import { cn } from "@/lib/utils";
import { homeFor, useMe } from "@/lib/use-me";

type Choice = "student" | "company";

const CHOICES: { value: Choice; title: string; text: string }[] = [
  {
    value: "student",
    title: "I'm a student",
    text: "Build a profile, upload your resume and apply to internships and jobs. Always free.",
  },
  {
    value: "company",
    title: "I'm hiring",
    text: "Register your company, get verified and receive screened applicants.",
  },
];

export default function OnboardingPage() {
  const router = useRouter();
  const { me, error, loading } = useMe();
  const [choice, setChoice] = useState<Choice | null>(null);
  const [agreed, setAgreed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  // Users who already chose a role go straight to their dashboard.
  useEffect(() => {
    if (me?.role) router.replace(homeFor(me));
    else if (me?.company) router.replace("/company");
  }, [me, router]);

  if (loading || me?.role || me?.company) return <Loading />;
  if (error || !me)
    return (
      <PageContainer>
        <ErrorBox message={error?.message ?? "Could not load your account."} />
      </PageContainer>
    );

  const alreadyAgreed = me.consents_accepted.terms && me.consents_accepted.privacy;

  async function onContinue() {
    if (!choice || !me) return;
    setSubmitError(null);
    setBusy(true);
    try {
      if (!alreadyAgreed) {
        await api("/consents", {
          method: "POST",
          body: JSON.stringify({
            consents: [
              { type: "terms", version: me.consent_versions.terms },
              { type: "privacy", version: me.consent_versions.privacy },
            ],
          }),
        });
      }
      router.push(choice === "student" ? "/student" : "/company");
    } catch (e) {
      setSubmitError(errorMessage(e));
      setBusy(false);
    }
  }

  return (
    <PageContainer>
      <h1 className="text-2xl font-semibold tracking-tight">Welcome to Hirerly</h1>
      <p className="mt-1 text-muted-foreground">
        How will you use Hirerly? You can&apos;t change this later.
      </p>

      <div className="mt-6 grid gap-3 sm:grid-cols-2">
        {CHOICES.map((c) => (
          <button
            key={c.value}
            type="button"
            onClick={() => setChoice(c.value)}
            aria-pressed={choice === c.value}
            className="text-left"
          >
            <Card
              className={cn(
                "h-full transition-colors",
                choice === c.value ? "ring-2 ring-primary" : "hover:bg-muted/50",
              )}
            >
              <CardHeader>
                <CardTitle>{c.title}</CardTitle>
                <CardDescription>{c.text}</CardDescription>
              </CardHeader>
            </Card>
          </button>
        ))}
      </div>

      {!alreadyAgreed && (
        <Card className="mt-6">
          <CardContent>
            <label className="flex items-start gap-3 text-sm">
              <input
                type="checkbox"
                className="mt-0.5 size-4 accent-primary"
                checked={agreed}
                onChange={(e) => setAgreed(e.target.checked)}
              />
              <span>
                I agree to the{" "}
                <Link href="/terms" target="_blank" className="underline">
                  Terms of Service
                </Link>{" "}
                and{" "}
                <Link href="/privacy" target="_blank" className="underline">
                  Privacy Policy
                </Link>
                , including how my data is used to match me with jobs.
              </span>
            </label>
          </CardContent>
        </Card>
      )}

      {submitError && (
        <div className="mt-4">
          <ErrorBox message={submitError} />
        </div>
      )}

      <Button
        className="mt-6 w-full sm:w-auto"
        size="lg"
        disabled={!choice || (!alreadyAgreed && !agreed) || busy}
        onClick={onContinue}
      >
        {busy ? "Saving…" : "Continue"}
      </Button>
    </PageContainer>
  );
}
