"use client";

import Image from "next/image";
import Link from "next/link";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
} from "react";

import {
  Activity,
  CheckCircle2,
  ChevronRight,
  CircleAlert,
  Clock3,
  Cloud,
  FileImage,
  History,
  LayoutDashboard,
  LoaderCircle,
  RefreshCw,
  Server,
  UploadCloud,
  Workflow,
  X,
} from "lucide-react";
import {
  fetchJobs,
  fetchJobDetails,
  submitImage,
  type Job,
  type JobDetails,
} from "@/lib/api";

import ExecutionDetails from "./ExecutionDetails";
import ModelInsights from "./ModelInsights";

type ApiState = "checking" | "online" | "offline";

type Notice = {
  type: "success" | "error";
  text: string;
} | null;

const workflowStages = [
  {
    name: "Validate image",
    description: "Check the uploaded file and object metadata.",
  },
  {
    name: "Resize image",
    description: "Generate the resized image.",
  },
  {
    name: "Watermark image",
    description: "Apply the configured image watermark.",
  },
  {
    name: "Store image",
    description: "Save the final processed image to S3.",
  },
];

function formatDate(value?: string): string {
  if (!value) return "Just now";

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

function formatStatus(status: string): string {
  return status
    .replaceAll("_", " ")
    .toLowerCase()
    .replace(/\b\w/g, (character) => character.toUpperCase());
}

function statusClass(status: string): string {
  switch (status) {
    case "SUCCEEDED":
      return "status-succeeded";

    case "FAILED":
    case "TIMED_OUT":
    case "ABORTED":
      return "status-failed";

    case "RUNNING":
      return "status-running";

    case "UPLOAD_PENDING":
      return "status-pending";

    default:
      return "status-neutral";
  }
}

export default function ColdWatchDashboard() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [apiState, setApiState] = useState<ApiState>("checking");

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  const [isUploading, setIsUploading] = useState(false);
  const [dragActive, setDragActive] = useState(false);

  const [notice, setNotice] = useState<Notice>(null);
  const [lastRefresh, setLastRefresh] = useState<Date | null>(null);
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);
  const [selectedJob, setSelectedJob] = useState<JobDetails | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);

  // Fetch jobs from the backend.
  const refreshJobs = useCallback(async () => {
    try {
      const result = await fetchJobs();

      setJobs(result);
      setSelectedJobId((current) => {
        if (current && result.some((job) => job.job_id === current)) {
          return current;
        }

        return result[0]?.job_id ?? null;
      });
      setApiState("online");
      setLastRefresh(new Date());
    } catch (error) {
      setApiState("offline");

      console.error("Could not retrieve jobs:", error);
    }
  }, []);

  // Refresh the job list when the page loads and periodically.
  useEffect(() => {
    void refreshJobs();

    const interval = window.setInterval(() => {
      void refreshJobs();
    }, 8000);

    return () => window.clearInterval(interval);
  }, [refreshJobs]);

  useEffect(() => {
    if (!selectedJobId) {
      setSelectedJob(null);
      return;
    }

    let active = true;

    async function loadSelectedJob() {
      try {
        const result = await fetchJobDetails(selectedJobId!);

        if (active) {
          setSelectedJob(result);
        }
      } catch (error) {
        console.error("Could not fetch execution details:", error);
      }
    }

    void loadSelectedJob();

    const interval = window.setInterval(() => {
      void loadSelectedJob();
    }, 2000);

    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, [selectedJobId]);

  // Generate and clean up image previews.
  useEffect(() => {
    if (!selectedFile) {
      setPreviewUrl(null);
      return;
    }

    const url = URL.createObjectURL(selectedFile);

    setPreviewUrl(url);

    return () => URL.revokeObjectURL(url);
  }, [selectedFile]);

  // Validate a selected image.
  function selectFile(file: File) {
    const supportedTypes = ["image/jpeg", "image/png"];

    if (!supportedTypes.includes(file.type)) {
      setNotice({
        type: "error",
        text: "Please choose a JPEG or PNG image.",
      });

      return;
    }

    setSelectedFile(file);
    setNotice(null);
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];

    if (file) {
      selectFile(file);
    }

    event.target.value = "";
  }

  function handleDragOver(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragActive(true);
  }

  function handleDragLeave(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragActive(false);
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();

    setDragActive(false);

    const file = event.dataTransfer.files?.[0];

    if (file) {
      selectFile(file);
    }
  }

  // Submit the selected image to the AWS pipeline.
  async function handleUpload() {
    if (!selectedFile || isUploading) {
      return;
    }

    setIsUploading(true);
    setNotice(null);

    try {
      const jobId = await submitImage(selectedFile);
      setSelectedJobId(jobId);

      setNotice({
        type: "success",
        text: `Job ${jobId.slice(0, 8)} was submitted successfully.`,
      });

      setSelectedFile(null);

      await refreshJobs();
    } catch (error) {
      setNotice({
        type: "error",
        text:
          error instanceof Error
            ? error.message
            : "Something went wrong while submitting the image.",
      });
    } finally {
      setIsUploading(false);
    }
  }

  const successfulJobs = jobs.filter(
    (job) => job.status === "SUCCEEDED",
  ).length;

  const failedJobs = jobs.filter((job) =>
    ["FAILED", "TIMED_OUT", "ABORTED"].includes(job.status),
  ).length;

  const runningJobs = jobs.filter((job) => job.status === "RUNNING").length;

  return (
    <div className="app-shell">
      {/* SIDEBAR */}

      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">cw</div>

          <div>
            <div className="brand-name">coldwatch</div>
            <div className="brand-caption">IMAGE OPERATIONS</div>
          </div>
        </div>

        <div className="sidebar-divider" />

        <div className="nav-section-label">WORKSPACE</div>

        <nav className="sidebar-nav">
          <Link href="/" className="nav-link active">
            <LayoutDashboard size={19} />
            <span>Overview</span>
          </Link>

          <Link href="/jobs" className="nav-link">
            <History size={19} />
            <span>Job history</span>
          </Link>

          <Link href="/research" className="nav-link">
            <Activity size={19} />
            <span>Research models</span>
          </Link>
        </nav>

        <div className="sidebar-divider sidebar-lower-divider" />

        <div className="sidebar-project">
          <div className="nav-section-label">AWS ENVIRONMENT</div>

          <div className="project-item">
            <Cloud size={17} />

            <div>
              <strong>Amazon Web Services</strong>
              <span>us-east-1</span>
            </div>
          </div>

          <div className="project-item">
            <Server size={17} />

            <div>
              <strong>Step Functions</strong>
              <span>Image processing workflow</span>
            </div>
          </div>
        </div>

        <div className="sidebar-footer">
          <span className="footer-indicator" />
          ColdWatch Research Project
        </div>
      </aside>

      {/* MAIN CONTENT */}

      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumbs">
            <span>Workspace</span>
            <ChevronRight size={15} />
            <strong>Overview</strong>
          </div>

          <div className="topbar-right">
            <div className={`connection-state ${apiState}`}>
              <span className="connection-dot" />

              {apiState === "online" && "API connected"}
              {apiState === "offline" && "API unavailable"}
              {apiState === "checking" && "Connecting"}
            </div>

            <button
              type="button"
              className="icon-button"
              onClick={() => void refreshJobs()}
              title="Refresh jobs"
              aria-label="Refresh jobs"
            >
              <RefreshCw size={17} />
            </button>
          </div>
        </header>

        <div className="dashboard-container">
          {/* PAGE INTRODUCTION */}

          <section className="page-intro" id="overview">
            <div>
              <h1>Image processing</h1>

              <p>
                Upload an image and run it through the ColdWatch serverless
                processing workflow.
              </p>

              <div className="workflow-reference">
                <span>STATE MACHINE</span>
                <code>coldwatch-image-processing-workflow</code>
                <span className="reference-separator">/</span>
                <span>us-east-1</span>
              </div>
            </div>
          </section>

          {/* SUMMARY */}

          <section className="summary-strip">
            <div className="summary-item">
              <span>Total runs</span>
              <strong>{jobs.length}</strong>
            </div>

            <div className="summary-item">
              <span>Successful</span>
              <strong className="summary-success">{successfulJobs}</strong>
            </div>

            <div className="summary-item">
              <span>Running</span>
              <strong>{runningJobs}</strong>
            </div>

            <div className="summary-item">
              <span>Failed</span>
              <strong className="summary-failed">{failedJobs}</strong>
            </div>
          </section>

          {/* API CONNECTION ERROR */}

          {apiState === "offline" && (
            <div className="api-warning">
              <CircleAlert size={18} />

              <div>
                <strong>Unable to retrieve jobs</strong>
                <p>
                  Check your API endpoint, API Gateway availability, and browser
                  CORS configuration.
                </p>
              </div>
            </div>
          )}

          {/* MAIN WORKSPACE */}

          <section className="workspace-grid">
            {/* IMAGE UPLOAD */}

            <div className="panel upload-panel">
              <div className="panel-heading">
                <div>
                  <h2>New processing run</h2>

                  <p>Select an image to send through the pipeline.</p>
                </div>

                <span className="format-note">JPEG / PNG</span>
              </div>

              <div
                className={`drop-zone ${dragActive ? "drag-active" : ""} ${
                  selectedFile ? "has-file" : ""
                }`}
                onDragOver={handleDragOver}
                onDragLeave={handleDragLeave}
                onDrop={handleDrop}
              >
                {selectedFile ? (
                  <div className="selected-file">
                    {previewUrl && (
                      <div className="preview-container">
                        <Image
                          src={previewUrl}
                          alt="Selected image preview"
                          width={84}
                          height={84}
                          unoptimized
                        />
                      </div>
                    )}

                    <div className="selected-file-details">
                      <strong>{selectedFile.name}</strong>

                      <span>{(selectedFile.size / 1024).toFixed(1)} KB</span>

                      <span className="file-ready">
                        <CheckCircle2 size={14} />
                        Ready for processing
                      </span>
                    </div>

                    <button
                      type="button"
                      className="remove-file"
                      onClick={() => setSelectedFile(null)}
                      aria-label="Remove selected image"
                    >
                      <X size={17} />
                    </button>
                  </div>
                ) : (
                  <div className="empty-drop-zone">
                    <UploadCloud size={32} strokeWidth={1.5} />

                    <h3>Drop an image here</h3>

                    <p>Select a JPEG or PNG file from your computer.</p>

                    <button
                      type="button"
                      className="browse-button"
                      onClick={() => fileInputRef.current?.click()}
                    >
                      Browse files
                    </button>
                  </div>
                )}

                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/jpeg,image/png"
                  hidden
                  onChange={handleFileChange}
                />
              </div>

              {/* UPLOAD NOTICE */}

              {notice && (
                <div className={`notice notice-${notice.type}`} role="status">
                  {notice.type === "success" ? (
                    <CheckCircle2 size={17} />
                  ) : (
                    <CircleAlert size={17} />
                  )}

                  <span>{notice.text}</span>
                </div>
              )}

              <div className="upload-footer">
                <div className="upload-information">
                  <FileImage size={16} />
                  <span>Files are uploaded directly to Amazon S3.</span>
                </div>

                <button
                  type="button"
                  className="primary-button"
                  disabled={!selectedFile || isUploading}
                  onClick={handleUpload}
                >
                  {isUploading ? (
                    <>
                      <LoaderCircle size={17} className="spin" />
                      Submitting...
                    </>
                  ) : (
                    <>
                      Start processing
                      <ChevronRight size={17} />
                    </>
                  )}
                </button>
              </div>
            </div>

            {/* WORKFLOW */}

            <ExecutionDetails job={selectedJob} />
          </section>

          {/* JOB HISTORY */}

          <section className="runs-section" id="runs">
            <div className="section-heading">
              <div>
                <h2>Recent runs</h2>

                <p>Processing jobs submitted to the ColdWatch workflow.</p>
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
                  onClick={() => void refreshJobs()}
                >
                  <RefreshCw size={15} />
                  Refresh
                </button>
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
                  {jobs.length > 0 ? (
                    jobs.slice(0, 10).map((job) => (
                      <tr
                        key={job.job_id}
                        className={
                          selectedJobId === job.job_id ? "selected" : ""
                        }
                        onClick={() => setSelectedJobId(job.job_id)}
                        style={{ cursor: "pointer" }}
                      >
                        <td>
                          <div className="job-file">
                            <FileImage size={17} />

                            <div>
                              <strong>
                                <Link
                                  href={`/jobs/${encodeURIComponent(job.job_id)}`}
                                  className="job-name-link"
                                >
                                  {job.filename || "Uploaded image"}
                                </Link>
                              </strong>

                              <span>{job.content_type || "Image"}</span>
                            </div>
                          </div>
                        </td>

                        <td>
                          <code title={job.job_id}>
                            {job.job_id.slice(0, 12)}
                          </code>
                        </td>

                        <td>{formatDate(job.created_at || job.started_at)}</td>

                        <td>
                          <span
                            className={`status-label ${statusClass(
                              job.status,
                            )}`}
                          >
                            {job.status === "RUNNING" && (
                              <span className="status-dot" />
                            )}

                            {job.status === "SUCCEEDED" && (
                              <CheckCircle2 size={13} />
                            )}

                            {job.status === "FAILED" && (
                              <CircleAlert size={13} />
                            )}

                            {formatStatus(job.status)}
                          </span>
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan={4} className="empty-table-cell">
                        <div className="empty-history">
                          <History size={27} />

                          <strong>No processing runs yet</strong>

                          <span>Upload an image to create your first run.</span>
                        </div>
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            <div className="table-footer">
              <span>
                Showing {Math.min(jobs.length, 10)} of {jobs.length} runs
              </span>

              <span>
                <Clock3 size={14} />
                Automatically refreshed every 8 seconds
              </span>
            </div>
          </section>

          {/* FOOTER */}

          <footer className="dashboard-footer">
            <span>ColdWatch</span>

            <span>Serverless image processing research</span>
          </footer>
        </div>
      </main>
    </div>
  );
}
