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
