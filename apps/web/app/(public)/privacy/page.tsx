import type { Metadata } from "next";

import { LegalPage } from "@/components/legal/legal-page";

export const metadata: Metadata = { title: "Privacy Policy" };

// Keep the version in sync with CURRENT_CONSENT_VERSIONS in apps/api/app/services/users.py.
export default function PrivacyPage() {
  return (
    <LegalPage title="Privacy Policy" version="2026-12-16">
      <h2>What we collect</h2>
      <p>
        Account details (email), your profile (education, skills, projects, links), your resume,
        and, for companies, business details.
      </p>
      <h2>How we use it</h2>
      <p>
        To match students with jobs, to run screening interviews, and to show applicants to the
        companies they apply to. Contact details are only shared after a company shortlists you.
      </p>
      <h2>Where it is stored</h2>
      <p>
        On our database and file-storage providers. Resumes are private and only shared through
        short-lived links.
      </p>
      <h2>Your rights (DPDP Act 2023)</h2>
      <p>
        You can ask for a copy of your data or ask us to delete it. A grievance officer contact will
        be listed here before launch.
      </p>
    </LegalPage>
  );
}
