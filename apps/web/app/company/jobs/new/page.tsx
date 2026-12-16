"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";

import { JobForm } from "@/components/jobs/job-form";
import { PageContainer } from "@/components/page-state";

export default function NewJobPage() {
  const router = useRouter();
  return (
    <PageContainer>
      <Link href="/company" className="text-sm text-muted-foreground hover:text-foreground">
        ← Back to jobs
      </Link>
      <h1 className="mt-2 text-2xl font-semibold tracking-tight">Post a job</h1>
      <p className="mb-6 text-muted-foreground">
        It is saved as a draft. Publish it from your dashboard when ready.
      </p>
      <JobForm onSaved={() => router.push("/company")} />
    </PageContainer>
  );
}
