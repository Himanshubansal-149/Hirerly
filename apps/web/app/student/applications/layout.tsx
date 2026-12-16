import type { Metadata } from "next";

export const metadata: Metadata = { title: "My applications", robots: { index: false } };

export default function Layout({ children }: LayoutProps<"/student/applications">) {
  return children;
}
