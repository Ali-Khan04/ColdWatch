"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import ImageInsights from "@/components/jobs/ImageInsights";
import RouteShell from "@/components/RouteShell";
import {
  ArrowLeft,
  CheckCircle2,
  CircleAlert,
  Clock3,
  LoaderCircle,
  Workflow,
  Server,
  FileImage,
  RefreshCw,
} from "lucide-react";

import { fetchJobDetails, type JobDetails } from "@/lib/api";

const stages = [
  {
    name: "ValidateImage",
    label: "Validate image",
    functionName: "coldwatch-validate-image",
  },
  {
    name: "ResizeImage",
    label: "Resize image",
    functionName: "coldwatch-resize-image",
  },
  {
    name: "WatermarkImage",
    label: "Watermark image",
    functionName: "coldwatch-watermark-image",
  },
  {
    name: "StoreImage",
    label: "Store image",
    functionName: "coldwatch-store-image",
  },
];

function time(value?: string | null) {
  if (!value) return "Not available";

  const date = new Date(value);

  return Number.isNaN(date.getTime()) ? "Not available" : date.toLocaleString();
}

function duration(value?: number | null) {
  if (value == null) return "Not completed";

  return value >= 1000
    ? `${(value / 1000).toFixed(2)} seconds`
    : `${value.toFixed(0)} ms`;
}

export default function JobDetailsPage() {
  const params = useParams<{ jobId: string }>();
  const jobId = params.jobId;

  const [job, setJob] = useState<JobDetails | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;

    async function load() {
      try {
        const result = await fetchJobDetails(jobId);

        if (active) {
          setJob(result);
          setError("");
        }
      } catch (err) {
        if (active) {
          setError(err instanceof Error ? err.message : "Unable to load job.");
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    void load();

    const interval = window.setInterval(() => {
      if (active) void load();
    }, 2000);

    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, [jobId]);

  const pipeline = job?.pipeline ?? [];

  return (
    <RouteShell>
      <main className="route-container">
        <Link href="/jobs" className="back-link">
          <ArrowLeft size={18} />
          Back to job history
        </Link>

        <div className="route-heading detail-heading">
          <div>
            <div className="route-breadcrumb">
              Workspace / Job history / Execution
            </div>

            <h1>Execution details</h1>

            <p>
              Detailed view of the image-processing workflow and its Lambda
              executions.
            </p>
          </div>

          <button
            className="secondary-button"
            onClick={() => window.location.reload()}
          >
            <RefreshCw size={17} />
            Refresh
          </button>
        </div>

        {loading && (
          <div className="loading-panel">
            <LoaderCircle className="spin" size={24} />
            Loading execution details...
          </div>
        )}

        {error && <div className="route-error">{error}</div>}

        {job && (
          <>
            <section className="job-identification">
              <div className="job-identification-icon">
                <FileImage size={25} />
              </div>

              <div className="job-identification-info">
                <h2>{job.filename || "Uploaded image"}</h2>
                <code>{job.job_id}</code>
              </div>

              <span
                className={`large-status ${
                  job.status === "SUCCEEDED"
                    ? "success"
                    : job.status === "FAILED"
                      ? "failed"
                      : "running"
                }`}
              >
                {job.status}
              </span>
            </section>

            <section className="detail-metrics">
              <div>
                <span>Submitted</span>
                <strong>{time(job.created_at)}</strong>
              </div>

              <div>
                <span>Execution started</span>
                <strong>
                  {time(job.execution_started_at || job.started_at)}
                </strong>
              </div>

              <div>
                <span>Execution finished</span>
                <strong>{time(job.execution_stopped_at)}</strong>
              </div>

              <div>
                <span>Input format</span>
                <strong>{job.content_type || "Unknown"}</strong>
              </div>
            </section>

            <section className="detail-layout">
              <div className="detail-main panel">
                <div className="detail-section-heading">
                  <div>
                    <h2>Lambda execution pipeline</h2>
                    <p>
                      Each stage is read from AWS Step Functions execution
                      history.
                    </p>
                  </div>
                  <Workflow size={21} />
                </div>

                <div className="execution-timeline">
                  {stages.map((definition, index) => {
                    const stage = pipeline.find(
                      (item) => item.state_name === definition.name,
                    );

                    const status = stage?.status || "PENDING";

                    return (
                      <div className="timeline-stage" key={definition.name}>
                        <div className="timeline-rail">
                          <div
                            className={`timeline-icon ${status.toLowerCase()}`}
                          >
                            {status === "SUCCEEDED" ? (
                              <CheckCircle2 size={19} />
                            ) : status === "FAILED" ? (
                              <CircleAlert size={19} />
                            ) : status === "RUNNING" ? (
                              <LoaderCircle size={19} className="spin" />
                            ) : (
                              <span>{index + 1}</span>
                            )}
                          </div>

                          {index !== stages.length - 1 && (
                            <div className="timeline-connector" />
                          )}
                        </div>

                        <div className="timeline-content">
                          <div className="timeline-title">
                            <div>
                              <h3>{definition.label}</h3>
                              <code>{definition.functionName}</code>
                            </div>

                            <span
                              className={`large-status ${
                                status === "SUCCEEDED"
                                  ? "success"
                                  : status === "FAILED"
                                    ? "failed"
                                    : status === "RUNNING"
                                      ? "running"
                                      : "pending"
                              }`}
                            >
                              {status}
                            </span>
                          </div>

                          <div className="timeline-times">
                            <span>Started: {time(stage?.started_at)}</span>

                            <span>Finished: {time(stage?.finished_at)}</span>

                            <strong>{duration(stage?.duration_ms)}</strong>
                          </div>

                          {stage?.error && (
                            <div className="stage-error-box">
                              <strong>{stage.error}</strong>
                              <p>
                                {stage.cause || "No additional cause reported."}
                              </p>
                            </div>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              <aside className="detail-side">
                <section className="panel side-panel">
                  <h2>Input object</h2>

                  <div className="object-field">
                    <span>Bucket</span>
                    <strong>{job.bucket || "Not available"}</strong>
                  </div>

                  <div className="object-field">
                    <span>S3 key</span>
                    <code>{job.input_key || "Not available"}</code>
                  </div>

                  <div className="object-field">
                    <span>Content type</span>
                    <strong>{job.content_type || "Not available"}</strong>
                  </div>
                </section>

                <section className="panel side-panel">
                  <h2>Output object</h2>

                  {job.workflow_output ? (
                    <>
                      <div className="object-field">
                        <span>Content type</span>
                        <strong>
                          {job.workflow_output.content_type || "Not available"}
                        </strong>
                      </div>

                      <div className="object-field">
                        <span>Output size</span>
                        <strong>
                          {job.workflow_output.size_bytes != null
                            ? `${(job.workflow_output.size_bytes / 1024).toFixed(1)} KB`
                            : "Not reported"}
                        </strong>
                      </div>

                      <div className="object-field">
                        <span>S3 key</span>
                        <code>{job.output_key || "Not available"}</code>
                      </div>

                      {job.result_url && (
                        <a
                          href={job.result_url}
                          target="_blank"
                          rel="noreferrer"
                          className="primary-link"
                        >
                          View processed image
                        </a>
                      )}
                    </>
                  ) : (
                    <p className="muted-paragraph">
                      The final output will appear here when the workflow
                      completes successfully.
                    </p>
                  )}
                </section>

                <section className="panel side-panel">
                  <h2>Execution metadata</h2>

                  <div className="object-field">
                    <span>State machine</span>
                    <strong>coldwatch-image-processing-workflow</strong>
                  </div>

                  <div className="object-field">
                    <span>Region</span>
                    <strong>us-east-1</strong>
                  </div>

                  <div className="object-field">
                    <span>Execution ARN</span>
                    <code>{job.execution_arn || "Not available"}</code>
                  </div>
                </section>
              </aside>
            </section>
            <ImageInsights jobId={jobId} />
          </>
        )}
      </main>
    </RouteShell>
  );
}
