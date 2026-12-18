"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { ErrorBox, Loading, PageContainer } from "@/components/page-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { api, errorMessage } from "@/lib/api";
import type { AdminCompany, AIUsage, CompanyStatus, Page } from "@/lib/types";
import { cn } from "@/lib/utils";
import { homeFor, useMe } from "@/lib/use-me";

const TABS: CompanyStatus[] = ["pending", "approved", "rejected"];
const PAGE_SIZE = 20;

export default function AdminPage() {
  const router = useRouter();
  const { me, error: meError, loading: meLoading } = useMe();
  const [tab, setTab] = useState<CompanyStatus>("pending");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<Page<AdminCompany> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!me) return;
    if (me.role !== "admin") {
      router.replace(homeFor(me));
      return;
    }
    let active = true;
    api<Page<AdminCompany>>(
      `/admin/companies?status=${tab}&limit=${PAGE_SIZE}&offset=${offset}`,
    ).then(
      (p) => {
        if (!active) return;
        setPage(p);
        setError(null);
      },
      (e) => active && setError(errorMessage(e)),
    );
    return () => {
      active = false;
    };
  }, [me, router, tab, offset, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);

  if (meLoading || (me?.role === "admin" && !page && !error)) return <Loading />;
  if (meError)
    return (
      <PageContainer>
        <ErrorBox message={meError.message} />
      </PageContainer>
    );
  if (me?.role !== "admin") return <Loading />;

  return (
    <PageContainer>
      <h1 className="text-2xl font-semibold tracking-tight">Admin</h1>
      <p className="text-muted-foreground">Review company registrations.</p>

      <AIUsageCard />

      <div className="mt-6 flex gap-2" role="tablist">
        {TABS.map((t) => (
          <Button
            key={t}
            role="tab"
            aria-selected={tab === t}
            variant={tab === t ? "default" : "outline"}
            size="sm"
            onClick={() => {
              setTab(t);
              setOffset(0);
              setPage(null);
            }}
            className="capitalize"
          >
            {t}
          </Button>
        ))}
      </div>

      {error && (
        <div className="mt-4">
          <ErrorBox message={error} />
        </div>
      )}

      <div className="mt-4 grid gap-4">
        {page?.items.length === 0 && <p className="text-muted-foreground">No {tab} companies.</p>}
        {page?.items.map((c) => (
          <CompanyReviewCard key={c.id} company={c} onChanged={reload} />
        ))}
      </div>

      {page && page.total > PAGE_SIZE && (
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

function CompanyReviewCard({
  company: c,
  onChanged,
}: {
  company: AdminCompany;
  onChanged: () => void;
}) {
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function act(action: "approve" | "reject") {
    setBusy(true);
    setError(null);
    try {
      await api(`/admin/companies/${c.id}/${action}`, {
        method: "POST",
        body: action === "reject" ? JSON.stringify({ reason }) : undefined,
      });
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
          {c.name}
          {c.owner_uses_free_email && <Badge variant="destructive">Free email</Badge>}
          {c.owner_email_matches_website && <Badge>Email matches website</Badge>}
        </CardTitle>
        <CardDescription>
          Registered by {c.owner_email ?? "unknown"} on{" "}
          {new Date(c.created_at).toLocaleDateString("en-IN")}
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-2 text-sm">
        <p>
          <span className="text-muted-foreground">Website: </span>
          {c.website ? (
            <a
              href={c.website}
              target="_blank"
              rel="noopener noreferrer nofollow"
              className="underline"
            >
              {c.website}
            </a>
          ) : (
            "none"
          )}
        </p>
        {c.industry && (
          <p>
            <span className="text-muted-foreground">Industry:</span> {c.industry}
          </p>
        )}
        {c.size && (
          <p>
            <span className="text-muted-foreground">Size:</span> {c.size}
          </p>
        )}
        {c.gst_number && (
          <p>
            <span className="text-muted-foreground">GSTIN:</span> {c.gst_number}
          </p>
        )}
        {c.description && (
          <p className="whitespace-pre-line text-muted-foreground">{c.description}</p>
        )}
        {c.rejection_reason && (
          <p>
            <span className="text-muted-foreground">Rejected because:</span> {c.rejection_reason}
          </p>
        )}

        {c.status === "pending" && (
          <div className={cn("mt-2 grid gap-2", rejecting && "rounded-lg border p-3")}>
            {rejecting ? (
              <>
                <label htmlFor={`reason-${c.id}`} className="font-medium">
                  Reason (shown to the company)
                </label>
                <Textarea
                  id={`reason-${c.id}`}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                />
                <div className="flex gap-2">
                  <Button
                    variant="destructive"
                    size="sm"
                    disabled={busy || reason.trim().length < 3}
                    onClick={() => act("reject")}
                  >
                    Confirm reject
                  </Button>
                  <Button variant="ghost" size="sm" onClick={() => setRejecting(false)}>
                    Cancel
                  </Button>
                </div>
              </>
            ) : (
              <div className="flex gap-2">
                <Button size="sm" disabled={busy} onClick={() => act("approve")}>
                  Approve
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={busy}
                  onClick={() => setRejecting(true)}
                >
                  Reject
                </Button>
              </div>
            )}
          </div>
        )}
        {error && <ErrorBox message={error} />}
      </CardContent>
    </Card>
  );
}

function AIUsageCard() {
  const [usage, setUsage] = useState<AIUsage | null>(null);
  useEffect(() => {
    let active = true;
    api<AIUsage>("/admin/ai-usage").then(
      (u) => active && setUsage(u),
      () => {},
    );
    return () => {
      active = false;
    };
  }, []);
  if (!usage) return null;
  const calls =
    Object.entries(usage.calls_today)
      .map(([k, v]) => `${k} ${v}`)
      .join(", ") || "none";
  return (
    <Card className="mt-6">
      <CardHeader>
        <CardTitle>AI usage today</CardTitle>
        <CardDescription>India time. New interviews pause when a limit is reached.</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-1 text-sm">
        <p>
          Interviews started: {usage.interviews_started_today} / {usage.max_interviews_per_day}
        </p>
        <p>
          Spend: ₹{usage.spend_today_inr}
          {usage.daily_spend_cap_inr > 0 ? ` / ₹${usage.daily_spend_cap_inr}` : " (no money cap)"}
        </p>
        <p className="text-muted-foreground">AI calls: {calls}</p>
        <p className="text-muted-foreground">
          Last 30 days: {usage.interviews_completed_30d} interviews, average ₹
          {usage.avg_cost_per_interview_inr_30d} each
        </p>
      </CardContent>
    </Card>
  );
}
