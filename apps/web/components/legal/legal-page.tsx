import type { ReactNode } from "react";

import { PageContainer } from "@/components/page-state";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

/** Layout for legal documents. The text is placeholder until a lawyer reviews it. */
export function LegalPage({
  title,
  version,
  children,
}: {
  title: string;
  version: string;
  children: ReactNode;
}) {
  return (
    <PageContainer>
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      <p className="mt-1 text-sm text-muted-foreground">Version {version}</p>
      <Alert className="mt-6">
        <AlertTitle>Draft: not yet reviewed by a lawyer</AlertTitle>
        <AlertDescription>
          This is placeholder text. It must be reviewed and replaced by a qualified lawyer before
          launch.
        </AlertDescription>
      </Alert>
      <div className="mt-6 grid gap-4 text-sm leading-6 [&_h2]:mt-2 [&_h2]:text-base [&_h2]:font-semibold">
        {children}
      </div>
    </PageContainer>
  );
}
