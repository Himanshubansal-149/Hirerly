"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { Field } from "@/components/field";
import { ErrorBox, Loading, PageContainer } from "@/components/page-state";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, api, errorMessage, fieldErrors } from "@/lib/api";
import type { Project, StudentProfile } from "@/lib/types";
import { homeFor, useMe } from "@/lib/use-me";

const MAX_RESUME_MB = 5;

type Form = {
  full_name: string;
  phone: string;
  college_name: string;
  college_email: string;
  degree: string;
  branch: string;
  graduation_year: string;
  cgpa: string;
  skills: string;
  github: string;
  linkedin: string;
  portfolio: string;
  preferred_roles: string;
  preferred_locations: string;
  projects: Project[];
};

const EMPTY: Form = {
  full_name: "",
  phone: "",
  college_name: "",
  college_email: "",
  degree: "",
  branch: "",
  graduation_year: "",
  cgpa: "",
  skills: "",
  github: "",
  linkedin: "",
  portfolio: "",
  preferred_roles: "",
  preferred_locations: "",
  projects: [],
};

const list = (s: string) =>
  s
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);
const orNull = (s: string) => (s.trim() ? s.trim() : null);

function toForm(p: StudentProfile): Form {
  return {
    full_name: p.full_name,
    phone: p.phone ?? "",
    college_name: p.college_name ?? "",
    college_email: p.college_email ?? "",
    degree: p.degree ?? "",
    branch: p.branch ?? "",
    graduation_year: p.graduation_year?.toString() ?? "",
    cgpa: p.cgpa ?? "",
    skills: p.skills.join(", "),
    github: p.links.github ?? "",
    linkedin: p.links.linkedin ?? "",
    portfolio: p.links.portfolio ?? "",
    preferred_roles: p.preferred_roles.join(", "),
    preferred_locations: p.preferred_locations.join(", "),
    projects: p.projects.map((x) => ({ ...x, url: x.url ?? "" })),
  };
}

function toBody(f: Form) {
  return {
    full_name: f.full_name,
    phone: orNull(f.phone),
    college_name: orNull(f.college_name),
    college_email: orNull(f.college_email),
    degree: orNull(f.degree),
    branch: orNull(f.branch),
    graduation_year: f.graduation_year ? Number(f.graduation_year) : null,
    cgpa: f.cgpa ? f.cgpa : null,
    skills: list(f.skills),
    links: {
      github: orNull(f.github),
      linkedin: orNull(f.linkedin),
      portfolio: orNull(f.portfolio),
    },
    preferred_roles: list(f.preferred_roles),
    preferred_locations: list(f.preferred_locations),
    projects: f.projects
      .filter((p) => p.title.trim())
      .map((p) => ({ title: p.title, description: p.description, url: orNull(p.url ?? "") })),
  };
}

export default function StudentPage() {
  const router = useRouter();
  const { me, error: meError, loading: meLoading } = useMe();
  const [profile, setProfile] = useState<StudentProfile | null>(null);
  const [form, setForm] = useState<Form>(EMPTY);
  const [loaded, setLoaded] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!me) return;
    if (me.role && me.role !== "student") {
      router.replace(homeFor(me));
      return;
    }
    if (!me.consents_accepted.terms || !me.consents_accepted.privacy) {
      router.replace("/onboarding");
      return;
    }
    let active = true;
    api<StudentProfile>("/students/me").then(
      (x) => {
        if (!active) return;
        setProfile(x);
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

  if (meLoading || (me && !loaded)) return <Loading label="Loading your profile…" />;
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
    setSaved(false);
    setErrors({});
    setFormError(null);
    try {
      const p = await api<StudentProfile>("/students/me", {
        method: "PUT",
        body: JSON.stringify(toBody(form)),
      });
      setProfile(p);
      setForm(toForm(p));
      setSaved(true);
    } catch (err) {
      setErrors(fieldErrors(err));
      setFormError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <PageContainer>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Your profile</h1>
          <p className="text-muted-foreground">Companies see this when you apply.</p>
          {profile && (
            <div className="mt-3 flex flex-wrap gap-2">
              <Link href="/jobs" className={buttonVariants({ size: "sm" })}>
                Browse jobs
              </Link>
              <Link
                href="/student/applications"
                className={buttonVariants({ size: "sm", variant: "outline" })}
              >
                My applications
              </Link>
            </div>
          )}
        </div>
        {profile && (
          <div className="flex items-center gap-2">
            {profile.college_verified && <Badge>Verified student</Badge>}
            <Badge variant="secondary">{profile.profile_completeness}% complete</Badge>
          </div>
        )}
      </div>

      <form onSubmit={onSave} className="mt-6 grid gap-6">
        <Card>
          <CardHeader>
            <CardTitle>About you</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <Field id="full_name" label="Full name" error={errors.full_name}>
              <Input id="full_name" required value={form.full_name} onChange={set("full_name")} />
            </Field>
            <Field
              id="phone"
              label="Phone"
              hint="Only shared after a company shortlists you."
              error={errors.phone}
            >
              <Input
                id="phone"
                type="tel"
                placeholder="+91 98765 43210"
                value={form.phone}
                onChange={set("phone")}
              />
            </Field>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Education</CardTitle>
            <CardDescription>
              Sign up with your college email (ending in .ac.in or .edu) to get a verified badge.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <Field id="college_name" label="College" error={errors.college_name}>
              <Input id="college_name" value={form.college_name} onChange={set("college_name")} />
            </Field>
            <Field id="college_email" label="College email" error={errors.college_email}>
              <Input
                id="college_email"
                type="email"
                value={form.college_email}
                onChange={set("college_email")}
              />
            </Field>
            <Field id="degree" label="Degree" error={errors.degree}>
              <Input
                id="degree"
                placeholder="B.Tech"
                value={form.degree}
                onChange={set("degree")}
              />
            </Field>
            <Field id="branch" label="Branch" error={errors.branch}>
              <Input
                id="branch"
                placeholder="Computer Science"
                value={form.branch}
                onChange={set("branch")}
              />
            </Field>
            <Field id="graduation_year" label="Graduation year" error={errors.graduation_year}>
              <Input
                id="graduation_year"
                type="number"
                inputMode="numeric"
                min={1990}
                max={2100}
                value={form.graduation_year}
                onChange={set("graduation_year")}
              />
            </Field>
            <Field id="cgpa" label="CGPA (optional)" hint="Out of 10." error={errors.cgpa}>
              <Input id="cgpa" inputMode="decimal" value={form.cgpa} onChange={set("cgpa")} />
            </Field>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Skills and links</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4">
            <Field
              id="skills"
              label="Skills"
              hint="Separate with commas, e.g. Python, SQL, React."
              error={errors.skills}
            >
              <Input id="skills" value={form.skills} onChange={set("skills")} />
            </Field>
            <div className="grid gap-4 sm:grid-cols-3">
              <Field id="github" label="GitHub" error={errors["links.github"]}>
                <Input
                  id="github"
                  type="url"
                  placeholder="https://github.com/you"
                  value={form.github}
                  onChange={set("github")}
                />
              </Field>
              <Field id="linkedin" label="LinkedIn" error={errors["links.linkedin"]}>
                <Input
                  id="linkedin"
                  type="url"
                  placeholder="https://linkedin.com/in/you"
                  value={form.linkedin}
                  onChange={set("linkedin")}
                />
              </Field>
              <Field id="portfolio" label="Portfolio" error={errors["links.portfolio"]}>
                <Input
                  id="portfolio"
                  type="url"
                  value={form.portfolio}
                  onChange={set("portfolio")}
                />
              </Field>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Projects</CardTitle>
            <CardDescription>Up to 10. Your best work first.</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4">
            {form.projects.map((p, i) => (
              <div key={i} className="grid gap-3 rounded-lg border p-3">
                <Field id={`p${i}-title`} label="Title" error={errors[`projects.${i}.title`]}>
                  <Input
                    id={`p${i}-title`}
                    value={p.title}
                    onChange={(e) =>
                      setForm((f) => ({
                        ...f,
                        projects: f.projects.map((x, j) =>
                          j === i ? { ...x, title: e.target.value } : x,
                        ),
                      }))
                    }
                  />
                </Field>
                <Field
                  id={`p${i}-desc`}
                  label="What did you build?"
                  error={errors[`projects.${i}.description`]}
                >
                  <Textarea
                    id={`p${i}-desc`}
                    maxLength={1000}
                    value={p.description}
                    onChange={(e) =>
                      setForm((f) => ({
                        ...f,
                        projects: f.projects.map((x, j) =>
                          j === i ? { ...x, description: e.target.value } : x,
                        ),
                      }))
                    }
                  />
                </Field>
                <Field id={`p${i}-url`} label="Link (optional)" error={errors[`projects.${i}.url`]}>
                  <Input
                    id={`p${i}-url`}
                    type="url"
                    value={p.url ?? ""}
                    onChange={(e) =>
                      setForm((f) => ({
                        ...f,
                        projects: f.projects.map((x, j) =>
                          j === i ? { ...x, url: e.target.value } : x,
                        ),
                      }))
                    }
                  />
                </Field>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="justify-self-start"
                  onClick={() =>
                    setForm((f) => ({ ...f, projects: f.projects.filter((_, j) => j !== i) }))
                  }
                >
                  Remove project
                </Button>
              </div>
            ))}
            {form.projects.length < 10 && (
              <Button
                type="button"
                variant="outline"
                className="justify-self-start"
                onClick={() =>
                  setForm((f) => ({
                    ...f,
                    projects: [...f.projects, { title: "", description: "", url: "" }],
                  }))
                }
              >
                Add project
              </Button>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>What are you looking for?</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <Field
              id="preferred_roles"
              label="Roles"
              hint="e.g. ML Intern, Backend Developer"
              error={errors.preferred_roles}
            >
              <Input
                id="preferred_roles"
                value={form.preferred_roles}
                onChange={set("preferred_roles")}
              />
            </Field>
            <Field
              id="preferred_locations"
              label="Locations"
              hint="e.g. Bengaluru, Remote"
              error={errors.preferred_locations}
            >
              <Input
                id="preferred_locations"
                value={form.preferred_locations}
                onChange={set("preferred_locations")}
              />
            </Field>
          </CardContent>
        </Card>

        {formError && <ErrorBox title="Could not save" message={formError} />}
        {saved && (
          <Alert role="status">
            <AlertDescription>Profile saved.</AlertDescription>
          </Alert>
        )}
        <Button
          type="submit"
          size="lg"
          disabled={saving}
          className="w-full sm:w-auto sm:justify-self-start"
        >
          {saving ? "Saving…" : profile ? "Save changes" : "Create profile"}
        </Button>
      </form>

      <ResumeCard
        profile={profile}
        onUploaded={(p) => setProfile(p)}
        currentSkills={list(form.skills)}
        onAddSkills={(sk) =>
          setForm((f) => ({ ...f, skills: [...list(f.skills), ...sk].join(", ") }))
        }
      />
    </PageContainer>
  );
}

function ResumeCard({
  profile,
  onUploaded,
  currentSkills,
  onAddSkills,
}: {
  profile: StudentProfile | null;
  onUploaded: (p: StudentProfile) => void;
  currentSkills: string[];
  onAddSkills: (skills: string[]) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function upload(file: File) {
    setError(null);
    if (file.type !== "application/pdf") return setError("Please choose a PDF file.");
    if (file.size > MAX_RESUME_MB * 1024 * 1024)
      return setError(`The file must be at most ${MAX_RESUME_MB} MB.`);
    setBusy(true);
    try {
      const body = new FormData();
      body.append("file", file);
      onUploaded(await api<StudentProfile>("/students/me/resume", { method: "POST", body }));
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  async function checkAgain() {
    setError(null);
    try {
      onUploaded(await api<StudentProfile>("/students/me"));
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  const have = new Set(currentSkills.map((x) => x.toLowerCase()));
  const suggested = (profile?.resume_parsed?.skills ?? []).filter(
    (x) => !have.has(x.toLowerCase()),
  );

  async function view() {
    setError(null);
    try {
      const { url } = await api<{ url: string }>("/students/me/resume-url");
      window.open(url, "_blank", "noopener,noreferrer");
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  return (
    <Card className="mt-6">
      <CardHeader>
        <CardTitle>Resume</CardTitle>
        <CardDescription>PDF only, up to {MAX_RESUME_MB} MB. Kept private.</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3">
        {!profile ? (
          <p className="text-sm text-muted-foreground">
            Create your profile first, then upload your resume.
          </p>
        ) : (
          <>
            {profile.resume_filename && (
              <div className="flex flex-wrap items-center gap-3 text-sm">
                <span className="font-medium">{profile.resume_filename}</span>
                <Button type="button" variant="link" size="sm" onClick={view}>
                  View
                </Button>
              </div>
            )}
            {profile.resume_parse_status === "pending" && (
              <p className="text-sm text-muted-foreground">
                Reading your resume… this can take a minute.{" "}
                <button type="button" className="underline" onClick={checkAgain}>
                  Check again
                </button>
              </p>
            )}
            {profile.resume_parse_status === "done" && suggested.length > 0 && (
              <div className="grid gap-2 rounded-lg border bg-muted/40 p-3 text-sm">
                <p>Skills we found in your resume that are not in your profile yet:</p>
                <div className="flex flex-wrap gap-1.5">
                  {suggested.map((x) => (
                    <Badge key={x} variant="outline">
                      {x}
                    </Badge>
                  ))}
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="justify-self-start"
                  onClick={() => onAddSkills(suggested)}
                >
                  Add to my skills
                </Button>
                <p className="text-xs text-muted-foreground">
                  Review them in the Skills field, then save your profile.
                </p>
              </div>
            )}
            {profile.resume_parse_status === "no_text" && (
              <p className="text-sm text-muted-foreground">
                We could not read text from this PDF (it may be a scanned image). Matching will use
                your profile; if you can, upload a PDF exported from Word or Google Docs.
              </p>
            )}
            {profile.resume_parse_status === "failed" && (
              <p className="text-sm text-muted-foreground">
                We could not read your resume automatically. Your profile skills are used instead.
              </p>
            )}
            <label className="grid gap-1.5 text-sm">
              <span className="font-medium">
                {profile.resume_filename ? "Replace resume" : "Upload resume"}
              </span>
              <input
                type="file"
                accept="application/pdf"
                disabled={busy}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  e.target.value = "";
                  if (f) void upload(f);
                }}
                className="text-sm file:mr-3 file:rounded-md file:border file:bg-background file:px-3 file:py-1.5 file:text-sm"
              />
            </label>
            {busy && <p className="animate-pulse text-sm text-muted-foreground">Uploading…</p>}
            {error && <ErrorBox title="Upload failed" message={error} />}
          </>
        )}
      </CardContent>
    </Card>
  );
}
