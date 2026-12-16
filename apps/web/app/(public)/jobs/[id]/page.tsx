import type { Metadata } from "next";
import { cacheLife } from "next/cache";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { ApplyButton } from "@/components/jobs/apply-button";
import { ErrorBox, PageContainer } from "@/components/page-state";
import { Badge } from "@/components/ui/badge";
import { EXPERIENCE_LABEL, JOB_TYPE_LABEL, formatDate, formatPay, locationLabel } from "@/lib/jobs";
import { PublicApiError, publicGet } from "@/lib/server-api";
import type { JobPublic } from "@/lib/types";

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Cached for a few minutes; shared by the page and its metadata. null = not found. */
async function getJob(id: string): Promise<JobPublic | null> {
  "use cache";
  cacheLife("minutes");
  if (!UUID_RE.test(id)) return null;
  try {
    return await publicGet<JobPublic>(`/jobs/${id}`);
  } catch (e) {
    if (e instanceof PublicApiError && (e.status === 404 || e.status === 422)) return null;
    throw e;
  }
}

export async function generateMetadata({ params }: PageProps<"/jobs/[id]">): Promise<Metadata> {
  const { id } = await params;
  const job = await getJob(id).catch(() => null);
  if (!job) return { title: "Job not found", robots: { index: false } };
  const summary = job.description.replace(/\s+/g, " ").slice(0, 155);
  return {
    title: `${job.title} at ${job.company.name}`,
    description: summary,
    alternates: { canonical: `/jobs/${job.id}` },
    openGraph: {
      title: `${job.title} at ${job.company.name}`,
      description: summary,
      type: "website",
    },
  };
}

export default function JobPage({ params }: PageProps<"/jobs/[id]">) {
  return (
    <PageContainer>
      <Suspense fallback={<p className="animate-pulse text-muted-foreground">Loading job…</p>}>
        <JobDetail params={params} />
      </Suspense>
    </PageContainer>
  );
}

const EMPLOYMENT_TYPE: Record<string, string> = {
  internship: "INTERN",
  full_time: "FULL_TIME",
  part_time: "PART_TIME",
};

/** schema.org JobPosting, so the job can appear in Google's job search. */
function jobPostingJsonLd(job: JobPublic) {
  const data: Record<string, unknown> = {
    "@context": "https://schema.org",
    "@type": "JobPosting",
    title: job.title,
    description: job.description,
    datePosted: job.published_at,
    validThrough: job.expires_at,
    employmentType: EMPLOYMENT_TYPE[job.job_type],
    directApply: true,
    hiringOrganization: {
      "@type": "Organization",
      name: job.company.name,
      ...(job.company.website ? { sameAs: job.company.website } : {}),
    },
    skills: job.required_skills.join(", "),
  };
  if (job.work_mode === "remote") {
    data.jobLocationType = "TELECOMMUTE";
    data.applicantLocationRequirements = { "@type": "Country", name: "India" };
  }
  if (job.location) {
    data.jobLocation = {
      "@type": "Place",
      address: { "@type": "PostalAddress", addressLocality: job.location, addressCountry: "IN" },
    };
  }
  if (job.stipend_min != null || job.stipend_max != null) {
    data.baseSalary = {
      "@type": "MonetaryAmount",
      currency: "INR",
      value: {
        "@type": "QuantitativeValue",
        minValue: job.stipend_min ?? job.stipend_max,
        maxValue: job.stipend_max ?? job.stipend_min,
        unitText: job.pay_period === "year" ? "YEAR" : "MONTH",
      },
    };
  }
  // Escape "<" so job text can never close the script tag.
  return JSON.stringify(data).replace(/</g, "\\u003c");
}

async function JobDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  let job: JobPublic | null;
  try {
    job = await getJob(id);
  } catch {
    return (
      <ErrorBox title="Could not load this job" message="Please refresh the page in a moment." />
    );
  }
  if (!job) notFound();

  return (
    <article>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: jobPostingJsonLd(job) }}
      />
      <p className="text-sm text-muted-foreground">{job.company.name}</p>
      <h1 className="mt-1 text-2xl font-semibold tracking-tight">{job.title}</h1>
      <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
        <Badge variant="secondary">{JOB_TYPE_LABEL[job.job_type]}</Badge>
        <Badge variant="outline">{EXPERIENCE_LABEL[job.experience_level]}</Badge>
        <span>{locationLabel(job.work_mode, job.location)}</span>
      </div>
      <dl className="mt-4 grid gap-1 text-sm sm:grid-cols-2">
        <div>
          <dt className="inline text-muted-foreground">Pay: </dt>
          <dd className="inline">{formatPay(job.stipend_min, job.stipend_max, job.pay_period)}</dd>
        </div>
        <div>
          <dt className="inline text-muted-foreground">Apply by: </dt>
          <dd className="inline">{formatDate(job.expires_at)}</dd>
        </div>
      </dl>

      <div className="mt-6">
        <ApplyButton jobId={job.id} />
      </div>

      {job.required_skills.length > 0 && (
        <section className="mt-8">
          <h2 className="font-semibold">Skills</h2>
          <div className="mt-2 flex flex-wrap gap-2">
            {job.required_skills.map((s) => (
              <Badge key={s} variant="outline">
                {s}
              </Badge>
            ))}
          </div>
        </section>
      )}

      <section className="mt-8">
        <h2 className="font-semibold">About the role</h2>
        <p className="mt-2 text-sm leading-6 whitespace-pre-line">{job.description}</p>
      </section>

      <section className="mt-8 rounded-xl border p-4 text-sm">
        <h2 className="font-semibold">About {job.company.name}</h2>
        <p className="mt-1 text-muted-foreground">
          {[job.company.industry, job.company.size && `${job.company.size} people`]
            .filter(Boolean)
            .join(" · ")}
        </p>
        {job.company.website && (
          <a
            href={job.company.website}
            target="_blank"
            rel="noopener noreferrer nofollow"
            className="mt-1 inline-block underline"
          >
            {job.company.website}
          </a>
        )}
      </section>
    </article>
  );
}
