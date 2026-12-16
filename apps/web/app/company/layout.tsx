import type { Metadata } from "next";

export const metadata: Metadata = { title: "Company dashboard", robots: { index: false } };

export default function Layout({ children }: LayoutProps<"/company">) {
  return children;
}
