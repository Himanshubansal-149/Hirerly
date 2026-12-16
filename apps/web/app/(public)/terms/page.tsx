import type { Metadata } from "next";

import { LegalPage } from "@/components/legal/legal-page";

export const metadata: Metadata = { title: "Terms of Service" };

// Keep the version in sync with CURRENT_CONSENT_VERSIONS in apps/api/app/services/users.py.
export default function TermsPage() {
  return (
    <LegalPage title="Terms of Service" version="2026-12-16">
      <h2>1. The service</h2>
      <p>
        Hirerly connects students with companies that are hiring. Students use Hirerly for free.
        Companies pay for job postings and screening.
      </p>
      <h2>2. Accounts</h2>
      <p>
        You must give accurate information and keep your password safe. One person, one account.
        Companies are reviewed before they can post jobs.
      </p>
      <h2>3. Acceptable use</h2>
      <p>
        No fake profiles, fake companies, spam, or attempts to misuse the platform or other
        people&apos;s data.
      </p>
      <h2>4. AI screening</h2>
      <p>
        Some applications include an AI screening interview. AI output is a recommendation; the
        hiring decision is always made by the company.
      </p>
      <h2>5. Contact</h2>
      <p>Questions or grievances: contact details will be added here before launch.</p>
    </LegalPage>
  );
}
