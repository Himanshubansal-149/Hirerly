"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { JobForm } from "@/components/jobs/job-form";
import { ErrorBox, Loading, PageContainer } from "@/components/page-state";
import { api, errorMessage } from "@/lib/api";
import type { JobOwner } from "@/lib/types";

export function EditJob() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [job, setJob] = useState<JobOwner | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api<JobOwner>(`/companies/me/jobs/${id}`).then(
      (j) => active && setJob(j),
      (e) => active && setError(errorMessage(e)),
    );
    return () => {
      active = false;
    };
  }, [id]);

  if (error)
    return (
      <PageContainer>
        <ErrorBox message={error} />
      </PageContainer>
    );
  if (!job) return <Loading />;
  return (
    <PageContainer>
      <Link href="/company" className="text-sm text-muted-foreground hover:text-foreground">
        ← Back to jobs
      </Link>
      <h1 className="mt-2 mb-6 text-2xl font-semibold tracking-tight">Edit job</h1>
      {["closed", "removed"].includes(job.status) ? (
        <ErrorBox title="This job can no longer be edited" message={`It is ${job.status}.`} />
      ) : (
        <JobForm job={job} onSaved={() => router.push("/company")} />
      )}
    </PageContainer>
  );
}
