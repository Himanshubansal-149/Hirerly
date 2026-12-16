import { Suspense } from "react";

import { Loading } from "@/components/page-state";

import { Applicants } from "./applicants";

export default function ApplicantsPage() {
  return (
    <Suspense fallback={<Loading />}>
      <Applicants />
    </Suspense>
  );
}
