"use client";
import { useI18n } from "@/lib/i18n";
import { isActive, useJobs } from "@/lib/queries";
import type { Job, JobIssue } from "@/lib/types";
import StatusMark from "./react-bits/StatusMark";
import { card, ErrorNote } from "./ui";

export function JobList({ collectionId }: { collectionId: string }) {
  const { t } = useI18n();
  const jobs = useJobs(collectionId);
  if (jobs.isError && !jobs.data) return <ErrorNote error={jobs.error} onRetry={() => jobs.refetch()} />;
  if (!jobs.data?.length) return null;
  const shown = jobs.data.filter((job, index) => index === 0 || isActive(job));
  const older = jobs.data.filter((job) => !shown.includes(job));
  return (
    <section>
      <h2 className="mb-3 text-xl">{t("job.title")}</h2>
      <ul className="space-y-3">{shown.map((job) => <JobRow key={job.id} job={job} />)}</ul>
      {older.length > 0 && (
        <details className="mt-3">
          <summary className="min-h-11 content-center font-semibold text-blue">{t("job.older")}</summary>
          <ul className="mt-2 space-y-3">{older.map((job) => <JobRow key={job.id} job={job} />)}</ul>
        </details>
      )}
    </section>
  );
}

function JobRow({ job }: { job: Job }) {
  const { t, date, server } = useI18n();
  const general = job.errors.filter((issue) => !issue.item); // about the job as a whole, not one file
  const headline =
    job.status === "queued" ? t("job.queued")
    : job.status === "failed" ? t("job.failed")
    : job.status === "done" ? t(job.errors.length ? "job.done_issues" : "job.done")
    : job.total ? t("job.running", { done: job.done, total: job.total })
    : t("job.listing");
  const counts = (["added", "updated", "unchanged", "removed"] as const).filter((key) => job[key] > 0).map((key) => t(`job.${key}`, { n: job[key] }));
  return (
    <li className={`${card} p-4`}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <StatusMark
          status={job.status === "queued" ? "pending" : job.status}
          progress={job.total ? job.done / job.total : undefined}
          statusText={headline}
          color="var(--blue)"
          doneColor="var(--leaf)"
          errorColor="var(--rose)"
          size={24}
        />
        <strong aria-hidden>{headline}</strong>
        {counts.length > 0 && <span className="text-soft">{counts.join(" · ")}</span>}
        {!isActive(job) && <span className="text-soft">{date(job.created_at)}</span>}
      </div>
      {job.status === "running" && job.current && <p className="mt-1 line-clamp-2 text-soft">{t("job.current", { item: job.current })}</p>}
      {general.map((issue, index) => <p key={index} className="mt-3 rounded-lg bg-rose-wash p-3" lang={server(issue.message).lang}>{server(issue.message).text}</p>)}
      <Issues kind="errors" issues={job.errors.filter((issue) => issue.item)} />
      <Issues kind="warnings" issues={job.warnings} />
    </li>
  );
}

function Issues({ kind, issues }: { kind: "errors" | "warnings"; issues: JobIssue[] }) {
  const { tn, server } = useI18n();
  if (!issues.length) return null;
  return (
    <details open className={`mt-3 rounded-lg p-3 ${kind === "errors" ? "bg-rose-wash" : "bg-amber-wash"}`}>
      <summary className="font-semibold">{tn(`job.${kind}`, issues.length)}</summary>
      <ul className="mt-2 max-h-80 space-y-2 overflow-y-auto">
        {issues.map((issue, index) => (
          <li key={index}>
            <span className="block font-semibold">{issue.item}</span>
            <span lang={server(issue.message).lang}>{server(issue.message).text}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}
