"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { CompanyJobs } from "@/components/company/company-jobs";
import { Field } from "@/components/field";
import { ErrorBox, Loading, PageContainer } from "@/components/page-state";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, api, errorMessage, fieldErrors } from "@/lib/api";
import type { Company } from "@/lib/types";
import { homeFor, useMe } from "@/lib/use-me";

const SIZES = ["1-10", "11-50", "51-200", "201-1000", "1000+"];

type Form = {
  name: string;
  website: string;
  industry: string;
  size: string;
  description: string;
  gst_number: string;
};

const EMPTY: Form = {
  name: "",
  website: "",
  industry: "",
  size: "",
  description: "",
  gst_number: "",
};
const orNull = (s: string) => (s.trim() ? s.trim() : null);

function toForm(c: Company): Form {
  return {
    name: c.name,
    website: c.website ?? "",
    industry: c.industry ?? "",
    size: c.size ?? "",
    description: c.description ?? "",
    gst_number: c.gst_number ?? "",
  };
}

const STATUS_TEXT: Record<Company["status"], { title: string; text: string }> = {
  pending: {
    title: "Waiting for approval",
    text: "We check every company before it can post jobs. This usually takes one working day.",
  },
  approved: {
    title: "Your company is approved",
    text: "You can post jobs and review applicants.",
  },
  rejected: {
    title: "Your registration was not approved",
    text: "Update your details below and save to send them for review again.",
  },
  suspended: {
    title: "This company account is suspended",
    text: "Please contact support.",
  },
};

export default function CompanyPage() {
  const router = useRouter();
  const { me, error: meError, loading: meLoading } = useMe();
  const [company, setCompany] = useState<Company | null>(null);
  const [form, setForm] = useState<Form>(EMPTY);
  const [loaded, setLoaded] = useState(false);
  const [saving, setSaving] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);

  useEffect(() => {
    if (!me) return;
    if (me.role && me.role !== "company") {
      router.replace(homeFor(me));
      return;
    }
    if (!me.consents_accepted.terms || !me.consents_accepted.privacy) {
      router.replace("/onboarding");
      return;
    }
    let active = true;
    api<Company>("/companies/me").then(
      (x) => {
        if (!active) return;
        setCompany(x);
        setForm(toForm(x));
        setLoaded(true);
      },
      (e) => {
        if (!active) return;
        // 404: nothing created yet; 403: role not chosen yet. Both just show the empty form.
        if (!(e instanceof ApiError && (e.status === 404 || e.status === 403))) {
          setFormError(errorMessage(e));
        }
        setLoaded(true);
      },
    );
    return () => {
      active = false;
    };
  }, [me, router]);

  if (meLoading || (me && !loaded)) return <Loading label="Loading your company…" />;
  if (meError)
    return (
      <PageContainer>
        <ErrorBox message={meError.message} />
      </PageContainer>
    );

  const set = (k: keyof Form) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [k]: e.target.value }));

  async function onSave(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setErrors({});
    setFormError(null);
    const body = JSON.stringify({
      name: form.name,
      website: form.website.trim(),
      industry: orNull(form.industry),
      size: orNull(form.size),
      description: orNull(form.description),
      gst_number: orNull(form.gst_number),
    });
    try {
      const c = company
        ? await api<Company>("/companies/me", { method: "PUT", body })
        : await api<Company>("/companies", { method: "POST", body });
      setCompany(c);
      setForm(toForm(c));
      setEditing(false);
    } catch (err) {
      setErrors(fieldErrors(err));
      setFormError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  const showForm = !company || editing || company.status === "rejected";
  const status = company ? STATUS_TEXT[company.status] : null;

  return (
    <PageContainer>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            {company ? company.name : "Register your company"}
          </h1>
          <p className="text-muted-foreground">
            {company
              ? "Company dashboard"
              : "Tell us about your company. An admin reviews every registration."}
          </p>
        </div>
        {company && (
          <Badge variant={company.status === "approved" ? "default" : "secondary"}>
            {company.status}
          </Badge>
        )}
      </div>

      {company && status && (
        <Alert
          className="mt-6"
          variant={
            company.status === "rejected" || company.status === "suspended"
              ? "destructive"
              : "default"
          }
        >
          <AlertTitle>{status.title}</AlertTitle>
          <AlertDescription>
            {company.status === "rejected" && company.rejection_reason ? (
              <>
                Reason: {company.rejection_reason}. {status.text}
              </>
            ) : (
              status.text
            )}
          </AlertDescription>
        </Alert>
      )}

      {company && !showForm && company.status !== "suspended" && (
        <Card className="mt-6">
          <CardHeader>
            <CardTitle>Company details</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-2 text-sm">
            <p>
              <span className="text-muted-foreground">Website:</span> {company.website}
            </p>
            {company.industry && (
              <p>
                <span className="text-muted-foreground">Industry:</span> {company.industry}
              </p>
            )}
            {company.size && (
              <p>
                <span className="text-muted-foreground">Size:</span> {company.size} people
              </p>
            )}
            {company.gst_number && (
              <p>
                <span className="text-muted-foreground">GSTIN:</span> {company.gst_number}
              </p>
            )}
            {company.description && <p className="whitespace-pre-line">{company.description}</p>}
            <Button
              variant="outline"
              className="mt-2 justify-self-start"
              onClick={() => setEditing(true)}
            >
              Edit details
            </Button>
          </CardContent>
        </Card>
      )}

      {showForm && (
        <form onSubmit={onSave} className="mt-6 grid gap-6">
          <Card>
            <CardHeader>
              <CardTitle>Company details</CardTitle>
              <CardDescription>
                Sign up with your work email: it helps us approve you faster.
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-2">
              <Field id="name" label="Company name" error={errors.name}>
                <Input id="name" required value={form.name} onChange={set("name")} />
              </Field>
              <Field id="website" label="Website" error={errors.website}>
                <Input
                  id="website"
                  type="url"
                  required
                  placeholder="https://yourcompany.com"
                  value={form.website}
                  onChange={set("website")}
                />
              </Field>
              <Field id="industry" label="Industry" error={errors.industry}>
                <Input
                  id="industry"
                  placeholder="e.g. SaaS, Fintech"
                  value={form.industry}
                  onChange={set("industry")}
                />
              </Field>
              <Field id="size" label="Company size" error={errors.size}>
                <select
                  id="size"
                  value={form.size}
                  onChange={set("size")}
                  className="h-8 rounded-lg border border-input bg-transparent px-2.5 text-sm"
                >
                  <option value="">Select…</option>
                  {SIZES.map((s) => (
                    <option key={s} value={s}>
                      {s} people
                    </option>
                  ))}
                </select>
              </Field>
              <Field id="gst_number" label="GSTIN (optional)" error={errors.gst_number}>
                <Input
                  id="gst_number"
                  maxLength={15}
                  value={form.gst_number}
                  onChange={set("gst_number")}
                />
              </Field>
              <div className="sm:col-span-2">
                <Field id="description" label="About the company" error={errors.description}>
                  <Textarea
                    id="description"
                    maxLength={3000}
                    rows={4}
                    value={form.description}
                    onChange={set("description")}
                  />
                </Field>
              </div>
            </CardContent>
          </Card>
          {formError && <ErrorBox title="Could not save" message={formError} />}
          <div className="flex gap-3">
            <Button type="submit" size="lg" disabled={saving}>
              {saving
                ? "Saving…"
                : company
                  ? company.status === "rejected"
                    ? "Save and resubmit"
                    : "Save changes"
                  : "Submit for approval"}
            </Button>
            {company && editing && (
              <Button
                type="button"
                variant="ghost"
                size="lg"
                onClick={() => {
                  setEditing(false);
                  setForm(toForm(company));
                }}
              >
                Cancel
              </Button>
            )}
          </div>
        </form>
      )}
      {company?.status === "approved" && !editing && <CompanyJobs />}
    </PageContainer>
  );
}
