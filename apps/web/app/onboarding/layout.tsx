import type { Metadata } from "next";

export const metadata: Metadata = { title: "Get started", robots: { index: false } };

export default function Layout({ children }: LayoutProps<"/onboarding">) {
  return children;
}
