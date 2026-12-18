import type { Metadata } from "next";

export const metadata: Metadata = { title: "AI interview", robots: { index: false } };

export default function Layout({ children }: LayoutProps<"/student/interview/[id]">) {
  return children;
}
