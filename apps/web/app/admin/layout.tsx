import type { Metadata } from "next";

export const metadata: Metadata = { title: "Admin", robots: { index: false } };

export default function Layout({ children }: LayoutProps<"/admin">) {
  return children;
}
