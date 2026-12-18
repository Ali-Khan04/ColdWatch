import Link from "next/link";

import {
  ArrowUpRight,
  CheckCircle2,
  CircleAlert,
  Clock3,
  FileImage,
  RefreshCw,
} from "lucide-react";

import type { Job } from "@/lib/api";

type Props = {
  jobs: Job[];
  loading: boolean;
  onRefresh: () => void;
  lastRefresh: Date | null;
};

function formatDate(value?: string) {
  if (!value) return "Unavailable";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "Unavailable";
  }

  return new Intl.DateTimeFormat("en", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

function StatusBadge({ status }: { status: string }) {
  const success = status === "SUCCEEDED";
  const failed = ["FAILED", "TIMED_OUT", "ABORTED"].includes(status);
  const running = status === "RUNNING";

  return (
    <span
      className={`large-status ${
        success
          ? "success"
          : failed
            ? "failed"
            : running
              ? "running"
              : "pending"
      }`}
    >
      {success && <CheckCircle2 size={15} />}
      {failed && <CircleAlert size={15} />}
      {running && <Clock3 size={15} />}

      {status.replaceAll("_", " ")}
    </span>
  );
}

export default function RecentJobsTable({
  jobs,
  loading,
  onRefresh,
  lastRefresh,
}: Props) {
  const recentJobs = jobs.slice(0, 5);

  return (
    <section className="runs-section">

      <div className="section-heading">
        <div>
          <h2>Recent runs</h2>
          <p>
            Latest image-processing jobs submitted to AWS.
          </p>
        </div>

        <div className="refresh-information">
          {lastRefresh && (
            <span>
              Updated{" "}
              {lastRefresh.toLocaleTimeString([], {
                hour: "2-digit",
                minute: "2-digit",
              })}
            </span>
          )}

          <button
            type="button"
            className="refresh-button"
            onClick={onRefresh}
            disabled={loading}
          >
            <RefreshCw size={16} />
            Refresh
          </button>

          <Link href="/jobs" className="details-link">
            All jobs
            <ArrowUpRight size={16} />
          </Link>
        </div>
      </div>

      <div className="table-container">
        <table className="jobs-table">

          <thead>
            <tr>
              <th>IMAGE</th>
              <th>JOB ID</th>
              <th>SUBMITTED</th>
              <th>STATUS</th>
            </tr>
          </thead>

          <tbody>
            {recentJobs.map((job) => (
              <tr key={job.job_id}>
                <td>
                  <div className="job-file">
                    <FileImage size={19} />

                    <div>
                      <strong>
                        <Link
                          href={`/jobs/${encodeURIComponent(job.job_id)}`}
                          className="job-name-link"
                        >
                          {job.filename || "Uploaded image"}
                        </Link>
                      </strong>

                      <span>
                        {job.content_type || "Image"}
                      </span>
                    </div>
                  </div>
                </td>

                <td>
                  <code title={job.job_id}>
                    {job.job_id.slice(0, 12)}
                  </code>
                </td>

                <td>
                  {formatDate(job.created_at)}
                </td>

                <td>
                  <StatusBadge status={job.status} />
                </td>
              </tr>
            ))}

            {!loading && recentJobs.length === 0 && (
              <tr>
                <td colSpan={4} className="empty-table-cell">
                  <div className="empty-history">
                    <FileImage size={28} />
                    <strong>No processing jobs yet</strong>
                    <span>Upload an image to create your first job.</span>
                  </div>
                </td>
              </tr>
            )}
          </tbody>

        </table>
      </div>

      <div className="table-footer">
        <span>
          Showing {recentJobs.length} of {jobs.length} jobs
        </span>

        <span>
          Automatically refreshed every 10 seconds
        </span>
      </div>

    </section>
  );
}
