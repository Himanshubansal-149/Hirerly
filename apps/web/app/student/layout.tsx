import type { Metadata } from "next";

export const metadata: Metadata = { title: "Student dashboard", robots: { index: false } };

export default function Layout({ children }: LayoutProps<"/student">) {
  return children;
}
