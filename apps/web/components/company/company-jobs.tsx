"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { ErrorBox } from "@/components/page-state";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, errorMessage } from "@/lib/api";
import { JOB_TYPE_LABEL, formatDate, locationLabel } from "@/lib/jobs";
import type { JobOwner, Page } from "@/lib/types";

const STATUS_VARIANT: Record<string, "default" | "secondary" | "outline" | "destructive"> = {
  active: "default",
  draft: "secondary",
  paused: "outline",
  closed: "outline",
  removed: "destructive",
};

/** The approved company's job list with lifecycle actions. */
export function CompanyJobs() {
  const [page, setPage] = useState<Page<JobOwner> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    api<Page<JobOwner>>("/companies/me/jobs?limit=100").then(
      (p) => active && setPage(p),
      (e) => active && setError(errorMessage(e)),
    );
    return () => {
      active = false;
    };
  }, [version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);

  return (
    <section className="mt-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-semibold tracking-tight">Your jobs</h2>
        <Link href="/company/jobs/new" className={buttonVariants()}>
          Post a job
        </Link>
      </div>
      {error && (
        <div className="mt-4">
          <ErrorBox message={error} />
        </div>
      )}
      {!page && !error && <p className="mt-4 animate-pulse text-muted-foreground">Loading jobs…</p>}
      {page?.items.length === 0 && (
        <p className="mt-4 text-muted-foreground">
          No jobs yet. Post your first one: it is free during early access.
        </p>
      )}
      <div className="mt-4 grid gap-4">
        {page?.items.map((job) => (
          <JobRow key={job.id} job={job} onChanged={reload} />
        ))}
      </div>
    </section>
  );
}

function JobRow({ job, onChanged }: { job: JobOwner; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function act(action: "publish" | "pause" | "close") {
    if (action === "close" && !window.confirm("Close this job? It cannot be reopened.")) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/jobs/${job.id}/${action}`, { method: "POST" });
      onChanged();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  const editable = ["draft", "active", "paused"].includes(job.status);
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2">
          {job.status === "active" ? (
            <Link href={`/jobs/${job.id}`} className="hover:underline">
              {job.title}
            </Link>
          ) : (
            job.title
          )}
          <Badge variant={STATUS_VARIANT[job.status]}>{job.status}</Badge>
        </CardTitle>
        <CardDescription>
          {JOB_TYPE_LABEL[job.job_type]} · {locationLabel(job.work_mode, job.location)}
          {job.expires_at && job.status === "active" && ` · Closes ${formatDate(job.expires_at)}`}
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3 text-sm">
        {job.status === "removed" && job.removed_reason && (
          <p className="text-destructive">Removed by Hirerly: {job.removed_reason}</p>
        )}
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href={`/company/jobs/${job.id}/applicants`}
            className={buttonVariants({ variant: "outline", size: "sm" })}
          >
            Applicants ({job.applicant_count ?? 0})
          </Link>
          {editable && (
            <Link
              href={`/company/jobs/${job.id}/edit`}
              className={buttonVariants({ variant: "ghost", size: "sm" })}
            >
              Edit
            </Link>
          )}
          {(job.status === "draft" || job.status === "paused") && (
            <Button size="sm" disabled={busy} onClick={() => act("publish")}>
              {job.status === "draft" ? "Publish" : "Resume"}
            </Button>
          )}
          {job.status === "active" && (
            <Button size="sm" variant="outline" disabled={busy} onClick={() => act("pause")}>
              Pause
            </Button>
          )}
          {editable && (
            <Button size="sm" variant="ghost" disabled={busy} onClick={() => act("close")}>
              Close
            </Button>
          )}
        </div>
        {error && <ErrorBox message={error} />}
      </CardContent>
    </Card>
  );
}
