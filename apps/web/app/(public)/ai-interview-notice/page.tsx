import type { Metadata } from "next";

import { LegalPage } from "@/components/legal/legal-page";

export const metadata: Metadata = { title: "AI Interview Notice" };

// Keep the version in sync with CURRENT_CONSENT_VERSIONS in apps/api/app/services/users.py.
export default function AiInterviewNoticePage() {
  return (
    <LegalPage title="AI Interview Notice" version="2026-12-16">
      <p>
        Some applications include a short text interview conducted by an AI system. Your answers are
        scored against a rubric for the role. Your name and college are removed before scoring.
      </p>
      <p>
        The score is a recommendation to the company, not a decision. The company decides whether to
        take your application further.
      </p>
      <p>
        We record basic signals such as pasted text and switching tabs. These are shown to the
        company as signals, never as proof, and never cause automatic rejection.
      </p>
    </LegalPage>
  );
}
