"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { fetchJobs, submitImage, type Job } from "@/lib/api";

import { describeImage, saveActiveImage } from "@/lib/activeImage";

import DashboardStats from "./DashboardStats";
import ImageUploadPanel, {
  type UploadNotice,
} from "./ImageUploadPanel";
import RecentJobsTable from "./RecentJobsTable";

export default function DashboardPage() {
  const router = useRouter();

  const [jobs, setJobs] = useState<Job[]>([]);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);

  const [loading, setLoading] = useState(true);
  const [isUploading, setIsUploading] = useState(false);

  const [lastRefresh, setLastRefresh] = useState<Date | null>(null);
  const [error, setError] = useState("");

  const [notice, setNotice] = useState<UploadNotice>(null);

  // Load recent jobs from the backend.
  const refreshJobs = useCallback(async () => {
    try {
      const result = await fetchJobs();

      setJobs(result);
      setLastRefresh(new Date());
      setError("");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to retrieve processing jobs."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  // Load jobs on mount and refresh periodically.
  useEffect(() => {
    void refreshJobs();

    const interval = window.setInterval(() => {
      void refreshJobs();
    }, 10000);

    return () => window.clearInterval(interval);
  }, [refreshJobs]);

  // Validate a new file selection.
  function handleInvalidFile(message: string) {
    setNotice({
      type: "error",
      text: message,
    });
  }

  function handleFileSelected(file: File | null) {
    setSelectedFile(file);
    setNotice(null);
  }

  // Submit the image using the presigned S3 upload flow.
  async function handleUpload() {
    if (!selectedFile || isUploading) return;

    setIsUploading(true);
    setNotice(null);

    try {
      const jobId = await submitImage(selectedFile);

      // Share this image with the estimator and optimizer.
      try {
        saveActiveImage(await describeImage(selectedFile, jobId));
      } catch {
        saveActiveImage(null);
      }

      setNotice({
        type: "success",
        text: "Image submitted. Opening execution details...",
      });

      setSelectedFile(null);

      await refreshJobs();

      // Each upload gets its own execution-details route.
      router.push(`/jobs/${encodeURIComponent(jobId)}`);
    } catch (err) {
      setNotice({
        type: "error",
        text:
          err instanceof Error
            ? err.message
            : "Image submission failed.",
      });
    } finally {
      setIsUploading(false);
    }
  }

  return (
    <main className="route-container">

      <section className="route-heading dashboard-intro">
        <div>
          <div className="route-breadcrumb">
            Workspace / Overview
          </div>

          <h1>Image processing</h1>

          <p>
            Submit images to the ColdWatch serverless pipeline and
            monitor their processing results.
          </p>
        </div>
      </section>

      {error && (
        <div className="route-error">
          <strong>Unable to load jobs</strong>
          <p>{error}</p>
        </div>
      )}

      <DashboardStats jobs={jobs} />

      <div className="dashboard-content-grid">

        <ImageUploadPanel
          selectedFile={selectedFile}
          onFileSelected={handleFileSelected}
          onInvalidFile={handleInvalidFile}
          onSubmit={handleUpload}
          isUploading={isUploading}
          notice={notice}
        />

        <section className="panel dashboard-pipeline-summary">
          <div className="panel-heading">
            <div>
              <h2>Processing pipeline</h2>
              <p>Four sequential Lambda functions.</p>
            </div>
          </div>

          <div className="dashboard-pipeline-stages">
            {[
              "Validate image",
              "Resize image",
              "Watermark image",
              "Store image",
            ].map((stage, index) => (
              <div className="dashboard-pipeline-stage" key={stage}>
                <span>{index + 1}</span>
                <strong>{stage}</strong>
              </div>
            ))}
          </div>

          <p className="pipeline-note">
            Submit an image to open its live execution monitor.
            Individual Lambda states and timings are shown there.
          </p>
        </section>

      </div>

      <RecentJobsTable
        jobs={jobs}
        loading={loading}
        onRefresh={() => void refreshJobs()}
        lastRefresh={lastRefresh}
      />

    </main>
  );
}
