"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ClipboardEvent,
  type FormEvent,
} from "react";

import { ErrorBox, Loading, PageContainer } from "@/components/page-state";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, api, errorMessage } from "@/lib/api";
import type { InterviewState } from "@/lib/types";

const draftKey = (id: string, seq: number) => `interview:${id}:${seq}`;

export function InterviewRoom() {
  const { id } = useParams<{ id: string }>();
  const [state, setState] = useState<InterviewState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    api<InterviewState>(`/interviews/${id}`).then(
      (s) => active && setState(s),
      (e) => active && setError(errorMessage(e)),
    );
    return () => {
      active = false;
    };
  }, [id, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);

  if (error)
    return (
      <PageContainer>
        <ErrorBox message={error} />
      </PageContainer>
    );
  if (!state) return <Loading label="Loading your interview…" />;

  return (
    <PageContainer>
      <p className="text-sm text-muted-foreground">{state.company_name}</p>
      <h1 className="text-2xl font-semibold tracking-tight">{state.job_title}: AI interview</h1>
      <div className="mt-6">
        {state.status === "invited" && <Intro state={state} onStarted={setState} />}
        {state.status === "in_progress" && (
          <Room
            key={state.current_question?.sequence}
            state={state}
            onState={setState}
            onStale={reload}
          />
        )}
        {(state.status === "completed" || state.status === "flagged") && (
          <Alert role="status">
            <AlertTitle>Interview complete. Thank you!</AlertTitle>
            <AlertDescription>
              Your answers have been sent to {state.company_name}. You will see updates in{" "}
              <Link href="/student/applications" className="underline">
                My applications
              </Link>
              .
            </AlertDescription>
          </Alert>
        )}
        {state.status === "expired" && (
          <Alert variant="destructive">
            <AlertTitle>This invitation has expired</AlertTitle>
            <AlertDescription>
              Your application is still with the company as a normal application.
            </AlertDescription>
          </Alert>
        )}
      </div>
    </PageContainer>
  );
}

function Intro({
  state,
  onStarted,
}: {
  state: InterviewState;
  onStarted: (s: InterviewState) => void;
}) {
  const [agreed, setAgreed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    setBusy(true);
    setError(null);
    try {
      onStarted(
        await api<InterviewState>(`/interviews/${state.id}/start`, {
          method: "POST",
          body: JSON.stringify({ consent_version: state.consent_version }),
        }),
      );
    } catch (e) {
      setError(errorMessage(e));
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Before you start</CardTitle>
        <CardDescription>
          Invitation valid until {new Date(state.invite_expires_at).toLocaleString("en-IN")}.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4 text-sm">
        <ul className="grid list-disc gap-1 pl-5">
          <li>
            {state.question_count} questions, answered in text. An AI may ask a short follow-up.
          </li>
          <li>You have {state.time_limit_minutes} minutes once you start, and only one attempt.</li>
          <li>
            Answers can be up to {state.max_answer_chars} characters. Write in your own words.
          </li>
          <li>You can refresh or reconnect: your progress is saved after every answer.</li>
          <li>
            We note pasted text and switching tabs. These are shown to the company as signals, never
            as an automatic rejection.
          </li>
          <li>The AI score is a recommendation. The company makes the decision.</li>
        </ul>
        <label className="flex items-start gap-3">
          <input
            type="checkbox"
            className="mt-0.5 size-4 accent-primary"
            checked={agreed}
            onChange={(e) => setAgreed(e.target.checked)}
          />
          <span>
            I have read the{" "}
            <Link href="/ai-interview-notice" target="_blank" className="underline">
              AI Interview Notice
            </Link>{" "}
            and agree to an AI-assisted interview.
          </span>
        </label>
        {error && <ErrorBox title="Could not start" message={error} />}
        <Button size="lg" className="justify-self-start" disabled={!agreed || busy} onClick={start}>
          {busy ? "Preparing your questions…" : "Start interview"}
        </Button>
      </CardContent>
    </Card>
  );
}

function useCountdown(deadline: string | null): number | null {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  return deadline ? Math.max(0, Math.floor((new Date(deadline).getTime() - now) / 1000)) : null;
}

function Room({
  state,
  onState,
  onStale,
}: {
  state: InterviewState;
  onState: (s: InterviewState) => void;
  onStale: () => void;
}) {
  const q = state.current_question!;
  const key = draftKey(state.id, q.sequence);
  const [answer, setAnswer] = useState(() =>
    typeof window === "undefined" ? "" : (sessionStorage.getItem(key) ?? ""),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const shownAt = useRef(0);
  const pastes = useRef({ count: 0, chars: 0 });
  const secondsLeft = useCountdown(state.deadline);

  // A new question: start its timer and reset paste counters.
  useEffect(() => {
    shownAt.current = Date.now();
    pastes.current = { count: 0, chars: 0 };
  }, [q.sequence]);

  // Telemetry: leaving the tab or the window. Signals only.
  useEffect(() => {
    const send = (type: string) =>
      void api(`/interviews/${state.id}/events`, {
        method: "POST",
        body: JSON.stringify({ type }),
      }).catch(() => {});
    const onVisibility = () => document.hidden && send("tab_hidden");
    const onBlur = () => !document.hidden && send("focus_lost");
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("blur", onBlur);
    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("blur", onBlur);
    };
  }, [state.id]);

  function onPaste(e: ClipboardEvent<HTMLTextAreaElement>) {
    pastes.current.count += 1;
    pastes.current.chars += e.clipboardData.getData("text").length;
  }

  function onChange(value: string) {
    setAnswer(value);
    sessionStorage.setItem(key, value);
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!answer.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const next = await api<InterviewState>(`/interviews/${state.id}/answer`, {
        method: "POST",
        body: JSON.stringify({
          question_sequence: q.sequence,
          answer,
          time_taken_ms: Date.now() - shownAt.current,
          paste_count: pastes.current.count,
          pasted_chars: pastes.current.chars,
        }),
      });
      sessionStorage.removeItem(key);
      setAnswer("");
      onState(next);
    } catch (err) {
      if (
        err instanceof ApiError &&
        (err.code === "stale_question" || err.code === "interview_not_in_progress")
      ) {
        sessionStorage.removeItem(key);
        onStale();
      } else {
        setError(errorMessage(err));
      }
    } finally {
      setBusy(false);
    }
  }

  const minutes = secondsLeft == null ? null : Math.floor(secondsLeft / 60);
  const seconds = secondsLeft == null ? null : secondsLeft % 60;
  return (
    <form onSubmit={submit} className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <span>
          Question {q.number} of {state.question_count}
          {q.is_followup && (
            <Badge variant="secondary" className="ml-2">
              Follow-up
            </Badge>
          )}
        </span>
        {secondsLeft != null && (
          <span
            className={secondsLeft < 300 ? "font-medium text-destructive" : "text-muted-foreground"}
            aria-live="polite"
          >
            {minutes}:{String(seconds).padStart(2, "0")} left
          </span>
        )}
      </div>
      <Card>
        <CardContent>
          <p className="text-base leading-7">{q.text}</p>
        </CardContent>
      </Card>
      <Textarea
        aria-label="Your answer"
        rows={8}
        maxLength={state.max_answer_chars}
        value={answer}
        onChange={(e) => onChange(e.target.value)}
        onPaste={onPaste}
        placeholder="Type your answer…"
        autoFocus
      />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <span className="text-xs text-muted-foreground">
          {answer.length}/{state.max_answer_chars} characters · your draft is saved on this device
        </span>
        <Button type="submit" size="lg" disabled={busy || !answer.trim()}>
          {busy
            ? "Saving…"
            : q.number === state.question_count && !q.is_followup
              ? "Submit answer"
              : "Next"}
        </Button>
      </div>
      {error && (
        <ErrorBox
          title="Your answer was not sent"
          message={`${error} Your text is still here; try again.`}
        />
      )}
      {secondsLeft === 0 && (
        <p className="text-sm text-destructive">
          Time is up. Submit what you have; the interview will then close.
        </p>
      )}
      <Link
        href="/student/applications"
        className={buttonVariants({ variant: "ghost", size: "sm" }) + " justify-self-start"}
      >
        Leave and continue later (the timer keeps running)
      </Link>
    </form>
  );
}
