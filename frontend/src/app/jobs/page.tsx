"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowUpRight,
  RefreshCw,
  Search,
  FileImage,
  CheckCircle2,
  CircleAlert,
  Clock3,
} from "lucide-react";

import { fetchJobs, type Job } from "@/lib/api";
import RouteShell from "@/components/RouteShell";

function formatDate(value?: string) {
  if (!value) return "Unavailable";

  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? "Unavailable"
    : new Intl.DateTimeFormat("en", {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(date);
}

function Status({ status }: { status: string }) {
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
      {!success && !failed && running && <Clock3 size={15} />}
      {status.replaceAll("_", " ")}
    </span>
  );
}

export default function JobsPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      const data = await fetchJobs();
      setJobs(data);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to retrieve jobs.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();

    const interval = window.setInterval(() => {
      void refresh();
    }, 10000);

    return () => window.clearInterval(interval);
  }, [refresh]);

  const filteredJobs = useMemo(() => {
    return jobs.filter((job) => {
      const matchesSearch = `${job.filename ?? ""} ${job.job_id}`
        .toLowerCase()
        .includes(search.toLowerCase());

      const matchesStatus =
        statusFilter === "ALL" || job.status === statusFilter;

      return matchesSearch && matchesStatus;
    });
  }, [jobs, search, statusFilter]);

  return (
    <RouteShell>
      <main className="route-container">
        <div className="route-heading">
          <div>
            <div className="route-breadcrumb">Workspace / Job history</div>
            <h1>Processing jobs</h1>
            <p>
              Review submitted images and inspect individual workflow
              executions.
            </p>
          </div>

          <button className="secondary-button" onClick={() => void refresh()}>
            <RefreshCw size={17} />
            Refresh
          </button>
        </div>

        <div className="route-statistics">
          <div>
            <span>All jobs</span>
            <strong>{jobs.length}</strong>
          </div>
          <div>
            <span>Succeeded</span>
            <strong className="green-text">
              {jobs.filter((job) => job.status === "SUCCEEDED").length}
            </strong>
          </div>
          <div>
            <span>Running</span>
            <strong>
              {jobs.filter((job) => job.status === "RUNNING").length}
            </strong>
          </div>
          <div>
            <span>Failed</span>
            <strong className="red-text">
              {
                jobs.filter((job) =>
                  ["FAILED", "TIMED_OUT", "ABORTED"].includes(job.status),
                ).length
              }
            </strong>
          </div>
        </div>

        <div className="jobs-toolbar">
          <label className="search-field">
            <Search size={18} />
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search by image name or job ID"
            />
          </label>

          <select
            value={statusFilter}
            onChange={(event) => setStatusFilter(event.target.value)}
            className="filter-select"
          >
            <option value="ALL">All statuses</option>
            <option value="UPLOAD_PENDING">Upload pending</option>
            <option value="RUNNING">Running</option>
            <option value="SUCCEEDED">Succeeded</option>
            <option value="FAILED">Failed</option>
          </select>
        </div>

        {error && <div className="route-error">{error}</div>}

        <div className="large-table-wrap">
          <table className="large-table">
            <thead>
              <tr>
                <th>IMAGE</th>
                <th>JOB IDENTIFIER</th>
                <th>SUBMITTED</th>
                <th>STATUS</th>
                <th></th>
              </tr>
            </thead>

            <tbody>
              {filteredJobs.map((job) => (
                <tr key={job.job_id}>
                  <td>
                    <div className="table-image">
                      <FileImage size={21} />
                      <div>
                        <strong>{job.filename || "Uploaded image"}</strong>
                        <span>{job.content_type || "Image"}</span>
                      </div>
                    </div>
                  </td>

                  <td>
                    <code>{job.job_id}</code>
                  </td>

                  <td>{formatDate(job.created_at)}</td>

                  <td>
                    <Status status={job.status} />
                  </td>

                  <td>
                    <Link
                      href={`/jobs/${encodeURIComponent(job.job_id)}`}
                      className="details-link"
                    >
                      Details
                      <ArrowUpRight size={17} />
                    </Link>
                  </td>
                </tr>
              ))}

              {!loading && filteredJobs.length === 0 && (
                <tr>
                  <td colSpan={5} className="no-jobs">
                    No jobs match your search.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <p className="page-footnote">
          {filteredJobs.length} jobs displayed. The history includes previous
          uploads and test submissions.
        </p>
      </main>
    </RouteShell>
  );
}
