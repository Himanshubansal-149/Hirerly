"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { ErrorBox, Loading, PageContainer } from "@/components/page-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ScorecardPanel } from "@/components/company/scorecard-panel";
import { api, errorMessage } from "@/lib/api";
import { APPLICATION_STATUS_LABEL, RECOMMENDATION_LABEL, formatDate } from "@/lib/jobs";
import type { Applicant, JobOwner, Page } from "@/lib/types";

const FILTERS = ["", "applied", "shortlisted", "contacted", "rejected", "withdrawn"] as const;
const PAGE_SIZE = 20;

// Mirrors COMPANY_TRANSITIONS in apps/api/app/services/applications.py (the API enforces it).
const NEXT_ACTIONS: Record<
  string,
  { to: string; label: string; variant?: "outline" | "destructive" }[]
> = {
  applied: [
    { to: "shortlisted", label: "Shortlist" },
    { to: "rejected", label: "Reject", variant: "outline" },
  ],
  interview_completed: [
    { to: "shortlisted", label: "Shortlist" },
    { to: "rejected", label: "Reject", variant: "outline" },
  ],
  interview_pending: [{ to: "rejected", label: "Reject", variant: "outline" }],
  shortlisted: [
    { to: "contacted", label: "Mark contacted" },
    { to: "rejected", label: "Reject", variant: "outline" },
  ],
  contacted: [{ to: "rejected", label: "Reject", variant: "outline" }],
  rejected: [{ to: "shortlisted", label: "Move to shortlist", variant: "outline" }],
};

export function Applicants() {
  const { id } = useParams<{ id: string }>();
  const [job, setJob] = useState<JobOwner | null>(null);
  const [page, setPage] = useState<Page<Applicant> | null>(null);
  const [filter, setFilter] = useState<string>("");
  const [offset, setOffset] = useState(0);
  const [version, setVersion] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const status = filter ? `&status=${filter}` : "";
    Promise.all([
      api<JobOwner>(`/companies/me/jobs/${id}`),
      api<Page<Applicant>>(
        `/companies/me/jobs/${id}/applicants?limit=${PAGE_SIZE}&offset=${offset}${status}`,
      ),
    ]).then(
      ([j, p]) => {
        if (!active) return;
        setJob(j);
        setPage(p);
        setError(null);
      },
      (e) => active && setError(errorMessage(e)),
    );
    return () => {
      active = false;
    };
  }, [id, filter, offset, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);

  if (error)
    return (
      <PageContainer>
        <ErrorBox message={error} />
      </PageContainer>
    );
  if (!job || !page) return <Loading label="Loading applicants…" />;

  return (
    <PageContainer>
      <Link href="/company" className="text-sm text-muted-foreground hover:text-foreground">
        ← Back to jobs
      </Link>
      <h1 className="mt-2 text-2xl font-semibold tracking-tight">{job.title}</h1>
      <p className="text-muted-foreground">
        Applicants, best match first. Contact details appear once you shortlist someone.
      </p>

      <div className="mt-6 flex flex-wrap gap-2" role="tablist">
        {FILTERS.map((f) => (
          <Button
            key={f || "all"}
            role="tab"
            aria-selected={filter === f}
            size="sm"
            variant={filter === f ? "default" : "outline"}
            onClick={() => {
              setFilter(f);
              setOffset(0);
            }}
          >
            {f ? APPLICATION_STATUS_LABEL[f] : "All active"}
          </Button>
        ))}
      </div>

      <div className="mt-4 grid gap-4">
        {page.items.length === 0 && (
          <p className="text-muted-foreground">No applicants here yet.</p>
        )}
        {page.items.map((a) => (
          <ApplicantCard key={a.id} a={a} onChanged={reload} />
        ))}
      </div>

      {page.total > PAGE_SIZE && (
        <div className="mt-6 flex items-center gap-3 text-sm">
          <Button
            variant="outline"
            size="sm"
            disabled={offset === 0}
            onClick={() => setOffset(offset - PAGE_SIZE)}
          >
            Previous
          </Button>
          <span className="text-muted-foreground">
            {offset + 1}–{Math.min(offset + PAGE_SIZE, page.total)} of {page.total}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={offset + PAGE_SIZE >= page.total}
            onClick={() => setOffset(offset + PAGE_SIZE)}
          >
            Next
          </Button>
        </div>
      )}
    </PageContainer>
  );
}

function ApplicantCard({ a, onChanged }: { a: Applicant; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showScorecard, setShowScorecard] = useState(false);
  const s = a.student;
  const iv = a.interview;

  async function setStatus(to: string) {
    setBusy(true);
    setError(null);
    try {
      await api(`/applications/${a.id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status: to }),
      });
      onChanged();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  async function viewResume() {
    setError(null);
    try {
      const { url } = await api<{ url: string }>(`/applications/${a.id}/resume-url`);
      window.open(url, "_blank", "noopener,noreferrer");
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  const education = [s.degree, s.branch, s.graduation_year && `Class of ${s.graduation_year}`]
    .filter(Boolean)
    .join(" · ");
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2">
          {s.full_name}
          {s.college_verified && <Badge>Verified student</Badge>}
          <Badge variant="secondary">{APPLICATION_STATUS_LABEL[a.status] ?? a.status}</Badge>
          {a.match_score != null && <Badge variant="outline">Match {a.match_score}</Badge>}
          {iv?.overall_score != null && (
            <Badge>
              Interview {iv.overall_score} · {RECOMMENDATION_LABEL[iv.recommendation ?? ""]}
            </Badge>
          )}
          {iv && iv.flag_count > 0 && (
            <Badge variant="destructive">
              {iv.flag_count} signal{iv.flag_count > 1 ? "s" : ""}
            </Badge>
          )}
        </CardTitle>
        <CardDescription>
          {[s.college_name, education].filter(Boolean).join(" · ")}
          {s.cgpa && ` · CGPA ${s.cgpa}`} · Applied {formatDate(a.applied_at)}
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3 text-sm">
        {s.skills.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {s.skills.map((k) => (
              <Badge key={k} variant="outline">
                {k}
              </Badge>
            ))}
          </div>
        )}
        {s.projects.length > 0 && (
          <ul className="grid gap-1">
            {s.projects.slice(0, 3).map((p, i) => (
              <li key={i}>
                <span className="font-medium">{p.title}</span>
                {p.description && (
                  <span className="text-muted-foreground">: {p.description.slice(0, 160)}</span>
                )}
              </li>
            ))}
          </ul>
        )}
        <div className="flex flex-wrap gap-3">
          {s.links.github && (
            <a
              className="underline"
              href={s.links.github}
              target="_blank"
              rel="noopener noreferrer nofollow"
            >
              GitHub
            </a>
          )}
          {s.links.linkedin && (
            <a
              className="underline"
              href={s.links.linkedin}
              target="_blank"
              rel="noopener noreferrer nofollow"
            >
              LinkedIn
            </a>
          )}
          {s.links.portfolio && (
            <a
              className="underline"
              href={s.links.portfolio}
              target="_blank"
              rel="noopener noreferrer nofollow"
            >
              Portfolio
            </a>
          )}
          {s.has_resume && (
            <button type="button" className="underline" onClick={viewResume}>
              Resume (PDF)
            </button>
          )}
        </div>
        {iv && (
          <div className="grid gap-2">
            <p className="text-xs text-muted-foreground">
              AI interview:{" "}
              {iv.status === "invited"
                ? "invited, not started yet"
                : iv.status === "in_progress"
                  ? "in progress"
                  : iv.status === "expired"
                    ? "invitation expired"
                    : iv.scoring_status === "pending"
                      ? "completed, scorecard being prepared"
                      : "completed"}
            </p>
            {(iv.status === "completed" || iv.status === "flagged") && (
              <button
                type="button"
                className="justify-self-start text-sm underline"
                onClick={() => setShowScorecard((v) => !v)}
              >
                {showScorecard ? "Hide AI scorecard" : "View AI scorecard"}
              </button>
            )}
            {showScorecard && <ScorecardPanel interviewId={iv.id} />}
          </div>
        )}
        {a.contact_visible ? (
          <p className="rounded-lg bg-muted p-2">
            <span className="font-medium">Contact: </span>
            <a className="underline" href={`mailto:${s.email}`}>
              {s.email}
            </a>
            {s.phone && (
              <>
                {" "}
                ·{" "}
                <a className="underline" href={`tel:${s.phone.replace(/\s/g, "")}`}>
                  {s.phone}
                </a>
              </>
            )}
          </p>
        ) : (
          a.status !== "withdrawn" && (
            <p className="text-xs text-muted-foreground">Shortlist to see contact details.</p>
          )
        )}
        {(NEXT_ACTIONS[a.status] ?? []).length > 0 && (
          <div className="flex flex-wrap gap-2">
            {NEXT_ACTIONS[a.status].map((act) => (
              <Button
                key={act.to}
                size="sm"
                variant={act.variant ?? "default"}
                disabled={busy}
                onClick={() => setStatus(act.to)}
              >
                {act.label}
              </Button>
            ))}
          </div>
        )}
        {error && <ErrorBox message={error} />}
      </CardContent>
    </Card>
  );
}
