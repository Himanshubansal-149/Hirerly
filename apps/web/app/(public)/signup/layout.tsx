import type { Metadata } from "next";

export const metadata: Metadata = { title: "Create your account" };

export default function Layout({ children }: LayoutProps<"/signup">) {
  return children;
}
