import type { Metadata } from "next";

export const metadata: Metadata = { title: "Post a job", robots: { index: false } };

export default function Layout({ children }: LayoutProps<"/company/jobs/new">) {
  return children;
}
