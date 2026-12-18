"use client";

import {
  CheckCircle2,
  CircleAlert,
  Clock3,
  LoaderCircle,
  Workflow,
} from "lucide-react";

import type { JobDetails } from "@/lib/api";

type Props = {
  job: JobDetails | null;
};

const stages = [
  {
    state: "ValidateImage",
    label: "Validate image",
    functionName: "coldwatch-validate-image",
  },
  {
    state: "ResizeImage",
    label: "Resize image",
    functionName: "coldwatch-resize-image",
  },
  {
    state: "WatermarkImage",
    label: "Watermark image",
    functionName: "coldwatch-watermark-image",
  },
  {
    state: "StoreImage",
    label: "Store image",
    functionName: "coldwatch-store-image",
  },
];

function formatDuration(value?: number | null) {
  if (value == null) return "Not completed";

  return value >= 1000
    ? `${(value / 1000).toFixed(2)} s`
    : `${value.toFixed(0)} ms`;
}

export default function ExecutionDetails({ job }: Props) {
  const pipeline = job?.pipeline ?? [];

  return (
    <div className="panel workflow-panel" id="workflow">

      <div className="panel-heading">
        <div>
          <h2>Execution monitor</h2>

          <p>
            {job
              ? `Tracking ${job.filename || job.job_id.slice(0, 12)}`
              : "Select a submitted job to inspect its execution."}
          </p>
        </div>

        <Workflow size={20} className="heading-icon" />
      </div>

      <div className="stage-list">

        {stages.map((definition, index) => {
          const stage = pipeline.find(
            (item) => item.state_name === definition.state
          );

          const status = stage?.status ?? "PENDING";

          return (
            <div className="stage-row" key={definition.state}>

              <div className="stage-rail">
                <div className={`stage-number stage-${status.toLowerCase()}`}>

                  {status === "SUCCEEDED" ? (
                    <CheckCircle2 size={14} />
                  ) : status === "RUNNING" ? (
                    <LoaderCircle size={14} className="spin" />
                  ) : status === "FAILED" ? (
                    <CircleAlert size={14} />
                  ) : (
                    index + 1
                  )}

                </div>

                {index !== stages.length - 1 && (
                  <span className="stage-connector" />
                )}
              </div>

              <div className="stage-content">
                <strong>{definition.label}</strong>

                <p>{definition.functionName}</p>

                <div className="stage-meta">
                  <span className={`stage-status-text ${status.toLowerCase()}`}>
                    {status === "PENDING"
                      ? "Waiting"
                      : status === "RUNNING"
                        ? "Executing"
                        : status === "SUCCEEDED"
                          ? "Completed"
                          : "Failed"}
                  </span>

                  {stage?.duration_ms != null && (
                    <span>{formatDuration(stage.duration_ms)}</span>
                  )}

                  {stage?.status === "RUNNING" && (
                    <span>In progress</span>
                  )}
                </div>

                {stage?.error && (
                  <p className="stage-error">{stage.error}</p>
                )}

              </div>

            </div>
          );
        })}

      </div>

      {!job && (
        <div className="workflow-footer">
          <Clock3 size={15} />
          Submit an image or select a job to see live progress.
        </div>
      )}

      {job && !job.progress_available && (
        <div className="execution-warning">
          {job.progress_error || "Execution progress is unavailable."}
        </div>
      )}

      {job?.execution_error && (
        <div className="execution-error">
          <strong>{job.execution_error}</strong>
          <p>{job.execution_cause}</p>
        </div>
      )}

      {job?.workflow_output && (
        <div className="execution-output">

          <div className="output-heading">
            <CheckCircle2 size={17} />
            <strong>Workflow output</strong>
          </div>

          <div className="output-fields">
            <span>Content type</span>
            <strong>
              {job.workflow_output.content_type || "Not reported"}
            </strong>

            <span>Output size</span>
            <strong>
              {job.workflow_output.size_bytes != null
                ? `${(job.workflow_output.size_bytes / 1024).toFixed(1)} KB`
                : "Not reported"}
            </strong>

            <span>S3 key</span>
            <code>
              {job.output_key || "Not available"}
            </code>
          </div>

          {job.result_url && (
            <a
              href={job.result_url}
              target="_blank"
              rel="noreferrer"
              className="result-link"
            >
              Open processed image
            </a>
          )}

        </div>
      )}

      <div className="workflow-footer">
        <Workflow size={15} />
        Orchestrated by AWS Step Functions
      </div>

    </div>
  );
}
