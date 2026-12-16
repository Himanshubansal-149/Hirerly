import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { JobCard } from "@/components/jobs/job-card";
import { ErrorBox, PageContainer } from "@/components/page-state";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { EXPERIENCE_LABEL, JOB_TYPE_LABEL, WORK_MODE_LABEL } from "@/lib/jobs";
import { publicGet } from "@/lib/server-api";
import type { JobPublic, Page } from "@/lib/types";

export const metadata: Metadata = {
  title: "Internships and jobs for students",
  description:
    "Browse tech and AI internships and fresher jobs in India from verified companies. Apply free.",
  alternates: { canonical: "/jobs" },
};

const PAGE_SIZE = 20;
type Search = Record<string, string | string[] | undefined>;

const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? "";
const selectClass = "h-8 rounded-lg border border-input bg-transparent px-2.5 text-sm";

export default function JobsPage({ searchParams }: PageProps<"/jobs">) {
  return (
    <PageContainer>
      <h1 className="text-2xl font-semibold tracking-tight">Internships and jobs</h1>
      <p className="text-muted-foreground">From companies we have verified. Applying is free.</p>
      <Suspense
        fallback={<p className="mt-6 animate-pulse text-muted-foreground">Loading jobs…</p>}
      >
        <Results searchParams={searchParams} />
      </Suspense>
    </PageContainer>
  );
}

async function Results({ searchParams }: { searchParams: Promise<Search> }) {
  const sp = await searchParams;
  const filters = {
    q: one(sp.q),
    location: one(sp.location),
    work_mode: one(sp.work_mode),
    job_type: one(sp.job_type),
    experience_level: one(sp.experience_level),
    skills: one(sp.skills),
  };
  const offset = Math.max(0, Number.parseInt(one(sp.offset) || "0", 10) || 0);

  const query = new URLSearchParams();
  for (const [k, v] of Object.entries(filters)) {
    if (!v) continue;
    if (k === "skills") {
      for (const s of v
        .split(",")
        .map((x) => x.trim())
        .filter(Boolean)
        .slice(0, 10))
        query.append("skills", s);
    } else {
      query.set(k, v);
    }
  }
  query.set("limit", String(PAGE_SIZE));
  query.set("offset", String(offset));

  let page: Page<JobPublic> | null = null;
  try {
    page = await publicGet<Page<JobPublic>>(`/jobs?${query}`);
  } catch {
    // Shown below.
  }

  const pageHref = (newOffset: number) => {
    const p = new URLSearchParams(
      Object.entries(filters).filter(([, v]) => v) as [string, string][],
    );
    if (newOffset) p.set("offset", String(newOffset));
    const s = p.toString();
    return s ? `/jobs?${s}` : "/jobs";
  };

  return (
    <>
      <form
        method="get"
        action="/jobs"
        className="mt-6 grid gap-3 rounded-xl border p-4 sm:grid-cols-3"
      >
        <Input
          name="q"
          placeholder="Role, skill or company"
          defaultValue={filters.q}
          aria-label="Search"
          className="sm:col-span-2"
        />
        <Input
          name="location"
          placeholder="City"
          defaultValue={filters.location}
          aria-label="Location"
        />
        <select
          name="job_type"
          defaultValue={filters.job_type}
          aria-label="Job type"
          className={selectClass}
        >
          <option value="">Any type</option>
          {Object.entries(JOB_TYPE_LABEL).map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
        <select
          name="work_mode"
          defaultValue={filters.work_mode}
          aria-label="Work mode"
          className={selectClass}
        >
          <option value="">Any work mode</option>
          {Object.entries(WORK_MODE_LABEL).map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
        <select
          name="experience_level"
          defaultValue={filters.experience_level}
          aria-label="Experience"
          className={selectClass}
        >
          <option value="">Any experience</option>
          {Object.entries(EXPERIENCE_LABEL).map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
        <Input
          name="skills"
          placeholder="Skills, comma separated"
          defaultValue={filters.skills}
          aria-label="Skills"
          className="sm:col-span-2"
        />
        <div className="flex gap-2">
          <Button type="submit" className="flex-1">
            Search
          </Button>
          <Link
            href="/jobs"
            className="inline-flex items-center px-2 text-sm text-muted-foreground hover:text-foreground"
          >
            Clear
          </Link>
        </div>
      </form>

      <div className="mt-6 grid gap-3">
        {page === null && (
          <ErrorBox title="Could not load jobs" message="Please refresh the page in a moment." />
        )}
        {page && page.items.length === 0 && (
          <p className="text-muted-foreground">No jobs match these filters yet.</p>
        )}
        {page?.items.map((job) => (
          <JobCard key={job.id} job={job} />
        ))}
      </div>

      {page && page.total > PAGE_SIZE && (
        <nav className="mt-6 flex items-center gap-3 text-sm" aria-label="Pagination">
          {offset > 0 && (
            <Link href={pageHref(Math.max(0, offset - PAGE_SIZE))} className="underline">
              Previous
            </Link>
          )}
          <span className="text-muted-foreground">
            {offset + 1}–{Math.min(offset + PAGE_SIZE, page.total)} of {page.total}
          </span>
          {offset + PAGE_SIZE < page.total && (
            <Link href={pageHref(offset + PAGE_SIZE)} className="underline">
              Next
            </Link>
          )}
        </nav>
      )}
    </>
  );
}
