import { Suspense } from "react";

import { Loading } from "@/components/page-state";

import { InterviewRoom } from "./interview-room";

export default function InterviewPage() {
  return (
    <Suspense fallback={<Loading label="Loading your interview…" />}>
      <InterviewRoom />
    </Suspense>
  );
}
