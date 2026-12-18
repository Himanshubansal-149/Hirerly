"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { ErrorBox, Loading, PageContainer } from "@/components/page-state";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, errorMessage } from "@/lib/api";
import { APPLICATION_STATUS_LABEL, formatDate, locationLabel } from "@/lib/jobs";
import type { Page, StudentApplication } from "@/lib/types";

const WITHDRAWABLE = new Set([
  "applied",
  "interview_pending",
  "interview_completed",
  "shortlisted",
  "contacted",
]);

export default function MyApplicationsPage() {
  const [page, setPage] = useState<Page<StudentApplication> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    api<Page<StudentApplication>>("/students/me/applications?limit=100").then(
      (p) => active && setPage(p),
      (e) => active && setError(errorMessage(e)),
    );
    return () => {
      active = false;
    };
  }, [version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);

  if (error)
    return (
      <PageContainer>
        <ErrorBox message={error} />
      </PageContainer>
    );
  if (!page) return <Loading label="Loading your applications…" />;

  return (
    <PageContainer>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight">My applications</h1>
        <Link href="/jobs" className={buttonVariants({ variant: "outline" })}>
          Browse jobs
        </Link>
      </div>
      <div className="mt-6 grid gap-4">
        {page.items.length === 0 && (
          <p className="text-muted-foreground">
            You have not applied yet.{" "}
            <Link href="/jobs" className="underline">
              Find a job
            </Link>
            .
          </p>
        )}
        {page.items.map((a) => (
          <ApplicationRow key={a.id} a={a} onChanged={reload} />
        ))}
      </div>
    </PageContainer>
  );
}

function ApplicationRow({ a, onChanged }: { a: StudentApplication; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function withdraw() {
    if (!window.confirm("Withdraw this application? You cannot apply to this job again.")) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/applications/${a.id}/withdraw`, { method: "POST" });
      onChanged();
    } catch (e) {
      setError(errorMessage(e));
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2">
          {a.job_status === "active" ? (
            <Link href={`/jobs/${a.job_id}`} className="hover:underline">
              {a.job_title}
            </Link>
          ) : (
            a.job_title
          )}
          <Badge
            variant={
              a.status === "shortlisted" || a.status === "contacted" ? "default" : "secondary"
            }
          >
            {APPLICATION_STATUS_LABEL[a.status] ?? a.status}
          </Badge>
        </CardTitle>
        <CardDescription>
          {a.company_name} · {locationLabel(a.work_mode, a.location)} · Applied{" "}
          {formatDate(a.applied_at)}
        </CardDescription>
      </CardHeader>
      {a.interview_id &&
        (a.interview_status === "invited" || a.interview_status === "in_progress") && (
          <CardContent>
            <div className="grid gap-2 rounded-lg border bg-muted/40 p-3 text-sm">
              <p>
                {a.interview_status === "invited"
                  ? "You are invited to a short AI text interview for this job."
                  : "Your AI interview is in progress."}
              </p>
              <Link
                href={`/student/interview/${a.interview_id}`}
                className={buttonVariants({ size: "sm" }) + " justify-self-start"}
              >
                {a.interview_status === "invited" ? "Take AI interview" : "Continue interview"}
              </Link>
            </div>
          </CardContent>
        )}
      {(WITHDRAWABLE.has(a.status) || error) && (
        <CardContent className="grid gap-2">
          {WITHDRAWABLE.has(a.status) && (
            <Button
              variant="ghost"
              size="sm"
              className="justify-self-start"
              disabled={busy}
              onClick={withdraw}
            >
              Withdraw
            </Button>
          )}
          {error && <ErrorBox message={error} />}
        </CardContent>
      )}
    </Card>
  );
}
