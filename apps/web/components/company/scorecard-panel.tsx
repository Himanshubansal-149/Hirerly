"use client";

import { useEffect, useState } from "react";

import { ErrorBox } from "@/components/page-state";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { api, errorMessage } from "@/lib/api";
import { DIMENSION_LABEL, RECOMMENDATION_LABEL } from "@/lib/jobs";
import type { CompanyInterview } from "@/lib/types";

/** AI scorecard + transcript for one applicant. Always shows that the AI only recommends. */
export function ScorecardPanel({ interviewId }: { interviewId: string }) {
  const [data, setData] = useState<CompanyInterview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showTranscript, setShowTranscript] = useState(false);

  useEffect(() => {
    let active = true;
    api<CompanyInterview>(`/interviews/${interviewId}/scorecard`).then(
      (d) => active && setData(d),
      (e) => active && setError(errorMessage(e)),
    );
    return () => {
      active = false;
    };
  }, [interviewId]);

  if (error) return <ErrorBox message={error} />;
  if (!data)
    return <p className="animate-pulse text-sm text-muted-foreground">Loading scorecard…</p>;
  const sc = data.scorecard;

  return (
    <div className="grid gap-4 rounded-lg border p-3 text-sm">
      <Alert>
        <AlertDescription>{data.disclaimer}</AlertDescription>
      </Alert>

      {!sc && data.scoring_status === "pending" && (
        <p className="text-muted-foreground">
          The scorecard is being prepared. Check back in a few minutes.
        </p>
      )}
      {!sc && data.scoring_status === "needs_review" && (
        <p className="text-muted-foreground">
          The AI could not produce a reliable scorecard. Please review the transcript yourself.
        </p>
      )}

      {sc && (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-2xl font-semibold">{sc.overall_score}</span>
            <span className="text-muted-foreground">/ 100</span>
            <Badge>{RECOMMENDATION_LABEL[sc.recommendation]}</Badge>
            {data.end_reason === "time_limit" && <Badge variant="outline">Ran out of time</Badge>}
          </div>
          <p>{sc.summary}</p>

          <div className="grid gap-3">
            {Object.entries(sc.dimension_scores).map(([key, d]) => (
              <div key={key} className="grid gap-1">
                <div className="flex items-center justify-between">
                  <span className="font-medium">{DIMENSION_LABEL[key] ?? key}</span>
                  <span>{d.score}</span>
                </div>
                <div className="h-1.5 rounded-full bg-muted" aria-hidden>
                  <div className="h-1.5 rounded-full bg-primary" style={{ width: `${d.score}%` }} />
                </div>
                {d.evidence.map((ev, i) => (
                  <p key={i} className="text-xs text-muted-foreground">
                    “{ev}”
                  </p>
                ))}
              </div>
            ))}
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <p className="font-medium">Strengths</p>
              <ul className="mt-1 list-disc pl-5">
                {sc.strengths.map((x, i) => (
                  <li key={i}>{x}</li>
                ))}
              </ul>
            </div>
            <div>
              <p className="font-medium">Concerns</p>
              <ul className="mt-1 list-disc pl-5">
                {sc.concerns.map((x, i) => (
                  <li key={i}>{x}</li>
                ))}
              </ul>
            </div>
          </div>

          {sc.integrity_flags.length > 0 && (
            <div className="grid gap-1 rounded-lg bg-muted/60 p-2">
              <p className="font-medium">Integrity signals (not proof)</p>
              {sc.integrity_flags.map((f) => (
                <p key={f.code} className="text-xs">
                  <Badge
                    variant={f.severity === "high" ? "destructive" : "outline"}
                    className="mr-1"
                  >
                    {f.severity}
                  </Badge>
                  {f.detail}
                </p>
              ))}
            </div>
          )}
          <p className="text-xs text-muted-foreground">Rubric {sc.rubric_version}</p>
        </>
      )}

      <button
        type="button"
        className="justify-self-start text-sm underline"
        onClick={() => setShowTranscript((v) => !v)}
      >
        {showTranscript ? "Hide transcript" : "Show transcript"}
      </button>
      {showTranscript && (
        <ol className="grid gap-2">
          {data.transcript.map((m, i) => (
            <li
              key={i}
              className={m.role === "candidate" ? "rounded-lg bg-muted p-2" : "font-medium"}
            >
              {m.role === "interviewer" ? (m.is_followup ? "Follow-up: " : "Q: ") : ""}
              <span className="whitespace-pre-line">{m.content}</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
