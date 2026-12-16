import type { Metadata } from "next";

export const metadata: Metadata = { title: "Edit job", robots: { index: false } };

export default function Layout({ children }: LayoutProps<"/company/jobs/[id]/edit">) {
  return children;
}
