import type { ReactNode } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

export function PageContainer({ children }: { children: ReactNode }) {
  return <main className="mx-auto w-full max-w-3xl flex-1 px-5 py-8 sm:py-12">{children}</main>;
}

/** Loading message. The API may take a while to wake up on the free hosting tier. */
export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <PageContainer>
      <p className="animate-pulse text-muted-foreground" role="status">
        {label}
      </p>
    </PageContainer>
  );
}

export function ErrorBox({
  title = "Something went wrong",
  message,
}: {
  title?: string;
  message: string;
}) {
  return (
    <Alert variant="destructive">
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription>{message}</AlertDescription>
    </Alert>
  );
}
