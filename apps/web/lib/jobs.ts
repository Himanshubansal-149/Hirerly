/** Job display helpers shared by server and client components. */

export const JOB_TYPE_LABEL: Record<string, string> = {
  internship: "Internship",
  full_time: "Full-time",
  part_time: "Part-time",
};
export const WORK_MODE_LABEL: Record<string, string> = {
  onsite: "On-site",
  remote: "Remote",
  hybrid: "Hybrid",
};
export const EXPERIENCE_LABEL: Record<string, string> = {
  fresher: "Fresher",
  "0-1": "0–1 years",
  "1-3": "1–3 years",
  "3+": "3+ years",
};
export const APPLICATION_STATUS_LABEL: Record<string, string> = {
  applied: "Applied",
  interview_pending: "Interview pending",
  interview_completed: "Interview completed",
  shortlisted: "Shortlisted",
  rejected: "Not selected",
  contacted: "Contacted",
  withdrawn: "Withdrawn",
};

const inr = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

export function formatPay(min: number | null, max: number | null, period: string): string {
  const per = period === "year" ? "/year" : "/month";
  if (min == null && max == null) return "Not disclosed";
  if (min != null && max != null && min !== max)
    return `${inr.format(min)} – ${inr.format(max)}${per}`;
  return `${inr.format((min ?? max) as number)}${per}`;
}

export function formatDate(iso: string | null): string {
  return iso
    ? new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })
    : "";
}

export function locationLabel(workMode: string, location: string | null): string {
  if (workMode === "remote") return location ? `Remote (${location})` : "Remote";
  return [location, WORK_MODE_LABEL[workMode]].filter(Boolean).join(" · ");
}

export const RECOMMENDATION_LABEL: Record<string, string> = {
  strong_yes: "Strong yes",
  yes: "Yes",
  maybe: "Maybe",
  no: "No",
};

export const DIMENSION_LABEL: Record<string, string> = {
  technical_knowledge: "Technical knowledge",
  problem_solving: "Problem solving",
  communication: "Communication",
  relevance_to_role: "Relevance to role",
};
