import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { JOB_TYPE_LABEL, formatDate, formatPay, locationLabel } from "@/lib/jobs";
import type { JobPublic } from "@/lib/types";

export function JobCard({ job }: { job: JobPublic }) {
  return (
    <Link
      href={`/jobs/${job.id}`}
      className="block rounded-xl focus-visible:ring-2 focus-visible:ring-ring"
    >
      <Card className="transition-colors hover:bg-muted/40">
        <CardHeader>
          <CardTitle className="text-base">{job.title}</CardTitle>
          <CardDescription>
            {job.company.name} · {locationLabel(job.work_mode, job.location)}
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="secondary">{JOB_TYPE_LABEL[job.job_type]}</Badge>
            <span>{formatPay(job.stipend_min, job.stipend_max, job.pay_period)}</span>
          </div>
          {job.required_skills.length > 0 && (
            <p className="text-muted-foreground">{job.required_skills.slice(0, 6).join(" · ")}</p>
          )}
          <p className="text-xs text-muted-foreground">Posted {formatDate(job.published_at)}</p>
        </CardContent>
      </Card>
    </Link>
  );
}
