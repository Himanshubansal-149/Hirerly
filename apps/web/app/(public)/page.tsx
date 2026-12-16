import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";

// Phase 0 placeholder landing page. Real content arrives in later phases.
export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col justify-center gap-6 px-5 py-16">
      <p className="text-sm font-medium text-muted-foreground">Hirerly</p>
      <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">
        Internships and jobs for college students in India
      </h1>
      <p className="max-w-prose text-muted-foreground">
        Students apply for free. Companies get screened applicants with structured scorecards.
      </p>
      <div className="flex flex-col gap-3 sm:flex-row">
        <Link href="/signup" className={buttonVariants({ size: "lg" })}>
          I&apos;m a student
        </Link>
        <Link href="/signup" className={buttonVariants({ size: "lg", variant: "outline" })}>
          I&apos;m hiring
        </Link>
        <Link href="/jobs" className={buttonVariants({ size: "lg", variant: "ghost" })}>
          Browse jobs
        </Link>
      </div>
    </main>
  );
}
