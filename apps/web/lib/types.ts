/** Shapes returned by the Hirerly API (keep in sync with apps/api/app/schemas). */

export type Role = "student" | "company" | "admin";
export type CompanyStatus = "pending" | "approved" | "rejected" | "suspended";

export interface Me {
  id: string;
  email: string;
  role: Role | null;
  status: string;
  email_verified: boolean;
  consent_versions: Record<string, string>;
  consents_accepted: Record<string, boolean>;
  has_student_profile: boolean;
  company: {
    id: string;
    name: string;
    status: CompanyStatus;
    rejection_reason: string | null;
  } | null;
}

export interface Project {
  title: string;
  description: string;
  url: string | null;
}

export interface StudentProfile {
  id: string;
  full_name: string;
  phone: string | null;
  college_name: string | null;
  college_email: string | null;
  college_verified: boolean;
  degree: string | null;
  branch: string | null;
  graduation_year: number | null;
  cgpa: string | null;
  skills: string[];
  projects: Project[];
  links: { github?: string | null; linkedin?: string | null; portfolio?: string | null };
  preferred_roles: string[];
  preferred_locations: string[];
  resume_filename: string | null;
  resume_uploaded_at: string | null;
  profile_completeness: number;
  resume_parse_status: "pending" | "done" | "failed" | "no_text" | null;
  resume_parsed: { skills?: string[] } | null;
}

export interface Company {
  id: string;
  name: string;
  website: string | null;
  industry: string | null;
  size: string | null;
  description: string | null;
  gst_number: string | null;
  status: CompanyStatus;
  rejection_reason: string | null;
  approved_at: string | null;
  created_at: string;
}

export interface AdminCompany extends Company {
  owner_email: string | null;
  owner_uses_free_email: boolean;
  owner_email_matches_website: boolean;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export type JobType = "internship" | "full_time" | "part_time";
export type WorkMode = "onsite" | "remote" | "hybrid";
export type ExperienceLevel = "fresher" | "0-1" | "1-3" | "3+";
export type JobStatus = "draft" | "active" | "paused" | "closed" | "removed";

export interface JobPublic {
  id: string;
  title: string;
  description: string;
  required_skills: string[];
  experience_level: ExperienceLevel;
  job_type: JobType;
  work_mode: WorkMode;
  location: string | null;
  stipend_min: number | null;
  stipend_max: number | null;
  pay_period: "month" | "year";
  published_at: string | null;
  expires_at: string | null;
  company: {
    id: string;
    name: string;
    website: string | null;
    industry: string | null;
    size: string | null;
  };
}

export interface JobOwner {
  id: string;
  title: string;
  description: string;
  required_skills: string[];
  experience_level: ExperienceLevel;
  job_type: JobType;
  work_mode: WorkMode;
  location: string | null;
  stipend_min: number | null;
  stipend_max: number | null;
  pay_period: "month" | "year";
  status: JobStatus;
  screening_enabled: boolean;
  match_threshold: number;
  interview_question_count: number;
  interview_focus: string | null;
  expires_at: string | null;
  published_at: string | null;
  removed_reason: string | null;
  created_at: string;
  updated_at: string;
  applicant_count?: number;
}

export interface StudentApplication {
  id: string;
  status: string;
  applied_at: string;
  status_changed_at: string;
  job_id: string;
  job_title: string;
  job_status: JobStatus;
  company_name: string;
  job_type: JobType;
  work_mode: WorkMode;
  location: string | null;
  interview_id: string | null;
  interview_status: InterviewStatus | null;
}

export interface Applicant {
  id: string;
  status: string;
  match_score: number | null;
  match_breakdown: Record<string, unknown>;
  applied_at: string;
  status_changed_at: string;
  contact_visible: boolean;
  interview: {
    id: string;
    status: InterviewStatus;
    scoring_status: "pending" | "done" | "needs_review" | null;
    overall_score: number | null;
    recommendation: Recommendation | null;
    flag_count: number;
  } | null;
  student: {
    full_name: string;
    college_name: string | null;
    college_verified: boolean;
    degree: string | null;
    branch: string | null;
    graduation_year: number | null;
    cgpa: string | null;
    skills: string[];
    projects: Project[];
    links: { github?: string | null; linkedin?: string | null; portfolio?: string | null };
    preferred_locations: string[];
    has_resume: boolean;
    email: string | null;
    phone: string | null;
  };
}

export type InterviewStatus = "invited" | "in_progress" | "completed" | "expired" | "flagged";
export type Recommendation = "strong_yes" | "yes" | "maybe" | "no";

export interface InterviewState {
  id: string;
  status: InterviewStatus;
  job_title: string;
  company_name: string;
  question_count: number;
  current_question: { sequence: number; text: string; number: number; is_followup: boolean } | null;
  invite_expires_at: string;
  started_at: string | null;
  deadline: string | null;
  completed_at: string | null;
  time_limit_minutes: number;
  max_answer_chars: number;
  consent_version: string;
}

export interface Dimension {
  score: number;
  evidence: string[];
}

export interface CompanyInterview {
  interview_id: string;
  application_id: string;
  status: InterviewStatus;
  scoring_status: "pending" | "done" | "needs_review" | null;
  end_reason: string | null;
  started_at: string | null;
  completed_at: string | null;
  disclaimer: string;
  scorecard: {
    overall_score: number;
    recommendation: Recommendation;
    dimension_scores: Record<string, Dimension>;
    strengths: string[];
    concerns: string[];
    summary: string;
    integrity_flags: { code: string; severity: string; detail: string }[];
    rubric_version: string;
  } | null;
  transcript: { role: "interviewer" | "candidate"; content: string; is_followup: boolean }[];
}

export interface AIUsage {
  interviews_started_today: number;
  max_interviews_per_day: number;
  spend_today_inr: string;
  daily_spend_cap_inr: number;
  calls_today: Record<string, number>;
  tokens_today: Record<string, number>;
  interviews_completed_30d: number;
  avg_cost_per_interview_inr_30d: string;
}
