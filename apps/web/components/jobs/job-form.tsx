"use client";

import { useState, type FormEvent } from "react";

import { Field } from "@/components/field";
import { ErrorBox } from "@/components/page-state";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api, errorMessage, fieldErrors } from "@/lib/api";
import { EXPERIENCE_LABEL, JOB_TYPE_LABEL, WORK_MODE_LABEL } from "@/lib/jobs";
import type { JobOwner } from "@/lib/types";

const selectClass = "h-8 rounded-lg border border-input bg-transparent px-2.5 text-sm";

type Form = {
  title: string;
  description: string;
  required_skills: string;
  experience_level: string;
  job_type: string;
  work_mode: string;
  location: string;
  stipend_min: string;
  stipend_max: string;
  pay_period: string;
  screening_enabled: boolean;
  match_threshold: string;
  interview_question_count: string;
  interview_focus: string;
  expires_on: string; // yyyy-mm-dd
};

const EMPTY: Form = {
  title: "",
  description: "",
  required_skills: "",
  experience_level: "fresher",
  job_type: "internship",
  work_mode: "onsite",
  location: "",
  stipend_min: "",
  stipend_max: "",
  pay_period: "month",
  screening_enabled: true,
  match_threshold: "60",
  interview_question_count: "6",
  interview_focus: "",
  expires_on: "",
};

function toForm(j: JobOwner): Form {
  return {
    title: j.title,
    description: j.description,
    required_skills: j.required_skills.join(", "),
    experience_level: j.experience_level,
    job_type: j.job_type,
    work_mode: j.work_mode,
    location: j.location ?? "",
    stipend_min: j.stipend_min?.toString() ?? "",
    stipend_max: j.stipend_max?.toString() ?? "",
    pay_period: j.pay_period,
    screening_enabled: j.screening_enabled,
    match_threshold: String(j.match_threshold),
    interview_question_count: String(j.interview_question_count),
    interview_focus: j.interview_focus ?? "",
    // Show the expiry as an Indian calendar date.
    expires_on: j.expires_at
      ? new Date(j.expires_at).toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" })
      : "",
  };
}

const num = (s: string) => (s.trim() === "" ? null : Number(s));

function toBody(f: Form) {
  return {
    title: f.title,
    description: f.description,
    required_skills: f.required_skills
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean),
    experience_level: f.experience_level,
    job_type: f.job_type,
    work_mode: f.work_mode,
    location: f.location.trim() || null,
    stipend_min: num(f.stipend_min),
    stipend_max: num(f.stipend_max),
    pay_period: f.pay_period,
    screening_enabled: f.screening_enabled,
    match_threshold: Number(f.match_threshold),
    interview_question_count: Number(f.interview_question_count),
    interview_focus: f.interview_focus.trim() || null,
    // End of the chosen day, India time.
    expires_at: f.expires_on ? `${f.expires_on}T23:59:59+05:30` : null,
  };
}

/** Create (job = undefined) or edit a job. Calls onSaved with the saved job. */
export function JobForm({ job, onSaved }: { job?: JobOwner; onSaved: (j: JobOwner) => void }) {
  const [form, setForm] = useState<Form>(job ? toForm(job) : EMPTY);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);

  const set = (k: keyof Form) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [k]: e.target.value }));

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErrors({});
    setFormError(null);
    try {
      const body = JSON.stringify(toBody(form));
      const saved = job
        ? await api<JobOwner>(`/jobs/${job.id}`, { method: "PUT", body })
        : await api<JobOwner>("/jobs", { method: "POST", body });
      onSaved(saved);
    } catch (err) {
      setErrors(fieldErrors(err));
      setFormError(errorMessage(err));
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-6">
      <Card>
        <CardHeader>
          <CardTitle>The role</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4">
          <Field id="title" label="Job title" error={errors.title}>
            <Input
              id="title"
              required
              placeholder="e.g. Machine Learning Intern"
              value={form.title}
              onChange={set("title")}
            />
          </Field>
          <Field
            id="description"
            label="Description"
            hint="What they will do, who you are looking for, perks. At least 30 characters."
            error={errors.description}
          >
            <Textarea
              id="description"
              required
              rows={8}
              maxLength={10000}
              value={form.description}
              onChange={set("description")}
            />
          </Field>
          <Field
            id="required_skills"
            label="Required skills"
            hint="Separate with commas, e.g. Python, SQL, React."
            error={errors.required_skills}
          >
            <Input
              id="required_skills"
              value={form.required_skills}
              onChange={set("required_skills")}
            />
          </Field>
          <div className="grid gap-4 sm:grid-cols-3">
            <Field id="job_type" label="Type" error={errors.job_type}>
              <select
                id="job_type"
                className={selectClass}
                value={form.job_type}
                onChange={set("job_type")}
              >
                {Object.entries(JOB_TYPE_LABEL).map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </select>
            </Field>
            <Field id="experience_level" label="Experience" error={errors.experience_level}>
              <select
                id="experience_level"
                className={selectClass}
                value={form.experience_level}
                onChange={set("experience_level")}
              >
                {Object.entries(EXPERIENCE_LABEL).map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </select>
            </Field>
            <Field id="work_mode" label="Work mode" error={errors.work_mode}>
              <select
                id="work_mode"
                className={selectClass}
                value={form.work_mode}
                onChange={set("work_mode")}
              >
                {Object.entries(WORK_MODE_LABEL).map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </select>
            </Field>
          </div>
          <Field
            id="location"
            label={form.work_mode === "remote" ? "Location (optional)" : "Location"}
            hint="City, e.g. Bengaluru."
            error={errors.location}
          >
            <Input
              id="location"
              required={form.work_mode !== "remote"}
              value={form.location}
              onChange={set("location")}
            />
          </Field>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Pay</CardTitle>
          <CardDescription>In rupees. Leave empty if you prefer not to disclose.</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-3">
          <Field id="stipend_min" label="From" error={errors.stipend_min}>
            <Input
              id="stipend_min"
              type="number"
              min={0}
              inputMode="numeric"
              value={form.stipend_min}
              onChange={set("stipend_min")}
            />
          </Field>
          <Field id="stipend_max" label="To" error={errors.stipend_max}>
            <Input
              id="stipend_max"
              type="number"
              min={0}
              inputMode="numeric"
              value={form.stipend_max}
              onChange={set("stipend_max")}
            />
          </Field>
          <Field id="pay_period" label="Per" error={errors.pay_period}>
            <select
              id="pay_period"
              className={selectClass}
              value={form.pay_period}
              onChange={set("pay_period")}
            >
              <option value="month">Month</option>
              <option value="year">Year</option>
            </select>
          </Field>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Screening</CardTitle>
          <CardDescription>
            Applicants whose match score reaches the threshold are invited to a short AI text
            interview. You get a scorecard for each one.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4">
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="size-4 accent-primary"
              checked={form.screening_enabled}
              onChange={(e) => setForm((f) => ({ ...f, screening_enabled: e.target.checked }))}
            />
            Use AI screening for this job
          </label>
          {form.screening_enabled && (
            <div className="grid gap-4 sm:grid-cols-2">
              <Field
                id="match_threshold"
                label="Match threshold (0–100)"
                error={errors.match_threshold}
              >
                <Input
                  id="match_threshold"
                  type="number"
                  min={0}
                  max={100}
                  value={form.match_threshold}
                  onChange={set("match_threshold")}
                />
              </Field>
              <Field
                id="interview_question_count"
                label="Interview questions (3–10)"
                error={errors.interview_question_count}
              >
                <Input
                  id="interview_question_count"
                  type="number"
                  min={3}
                  max={10}
                  value={form.interview_question_count}
                  onChange={set("interview_question_count")}
                />
              </Field>
              <div className="sm:col-span-2">
                <Field
                  id="interview_focus"
                  label="Focus areas (optional)"
                  hint="e.g. data structures, SQL joins, product sense."
                  error={errors.interview_focus}
                >
                  <Textarea
                    id="interview_focus"
                    rows={3}
                    maxLength={1000}
                    value={form.interview_focus}
                    onChange={set("interview_focus")}
                  />
                </Field>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Closing date</CardTitle>
          <CardDescription>
            Leave empty to keep the job open for 30 days after publishing.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Field id="expires_on" label="Apply by" error={errors.expires_at}>
            <Input
              id="expires_on"
              type="date"
              value={form.expires_on}
              onChange={set("expires_on")}
              className="max-w-48"
            />
          </Field>
        </CardContent>
      </Card>

      {formError && <ErrorBox title="Could not save" message={formError} />}
      <Button type="submit" size="lg" disabled={busy} className="justify-self-start">
        {busy ? "Saving…" : job ? "Save changes" : "Save as draft"}
      </Button>
    </form>
  );
}
