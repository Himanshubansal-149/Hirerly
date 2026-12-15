import type { Metadata } from "next";

export const metadata: Metadata = { title: "Student dashboard" };

// Placeholder. Built in a later phase (see ARCHITECTURE.md Section 12).
export default function StudentPage() {
  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-5 py-16">
      <h1 className="text-2xl font-semibold">Student dashboard</h1>
      <p className="mt-2 text-muted-foreground">Coming in a later phase.</p>
    </main>
  );
}
