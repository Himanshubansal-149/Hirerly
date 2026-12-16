import { Suspense } from "react";

import { Loading } from "@/components/page-state";

import { EditJob } from "./edit-job";

export default function EditJobPage() {
  return (
    <Suspense fallback={<Loading />}>
      <EditJob />
    </Suspense>
  );
}
