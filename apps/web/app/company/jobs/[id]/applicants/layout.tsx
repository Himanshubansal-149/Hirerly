import type { Metadata } from "next";

export const metadata: Metadata = { title: "Applicants", robots: { index: false } };

export default function Layout({ children }: LayoutProps<"/company/jobs/[id]/applicants">) {
  return children;
}
