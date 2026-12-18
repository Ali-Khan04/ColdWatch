export type Job = {
  job_id: string;
  status: string;
  filename?: string;
  content_type?: string;
  input_key?: string;
  output_key?: string;
  created_at?: string;
  started_at?: string;
  completed_at?: string;
};

type PresignResponse = {
  job_id: string;
  upload_url: string;
  bucket: string;
  key: string;
  expires_in: number;
};

type JobsResponse = {
  jobs: Job[];
};

type StartJobResponse = {
  job_id: string;
  status: string;
  execution_arn: string;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL;

function getApiUrl(path: string): string {
  if (!API_URL) {
    throw new Error(
      "NEXT_PUBLIC_API_URL is not configured. Check frontend/.env.local.",
    );
  }

  return `${API_URL.replace(/\/$/, "")}${path}`;
}

async function parseResponse<T>(response: Response): Promise<T> {
  const raw = await response.text();

  let data: unknown;

  try {
    data = raw ? JSON.parse(raw) : {};
  } catch {
    throw new Error(
      `The API returned an invalid response (HTTP ${response.status}).`,
    );
  }

  if (!response.ok) {
    let message = `Request failed with HTTP ${response.status}.`;

    if (typeof data === "object" && data !== null && "error" in data) {
      message = String(data.error);
    }

    throw new Error(message);
  }

  return data as T;
}

// Retrieve recent processing jobs.
export async function fetchJobs(): Promise<Job[]> {
  const response = await fetch(getApiUrl("/jobs"), {
    method: "GET",
    cache: "no-store",
  });

  const data = await parseResponse<JobsResponse>(response);

  return data.jobs ?? [];
}

// Upload an image to S3 and submit its processing job.
export async function submitImage(file: File): Promise<string> {
  // 1. Request a presigned S3 upload URL.
  const presignResponse = await fetch(getApiUrl("/uploads/presign"), {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      filename: file.name,
      content_type: file.type,
      content_length: file.size,
    }),
  });

  const presign = await parseResponse<PresignResponse>(presignResponse);

  // 2. Upload the actual image directly to S3.
  const uploadResponse = await fetch(presign.upload_url, {
    method: "PUT",
    headers: {
      "Content-Type": file.type,
    },
    body: file,
  });

  if (!uploadResponse.ok) {
    throw new Error(`S3 upload failed with HTTP ${uploadResponse.status}.`);
  }

  // 3. Tell the backend to start the Step Functions workflow.
  const jobResponse = await fetch(getApiUrl("/jobs"), {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      job_id: presign.job_id,
    }),
  });

  const job = await parseResponse<StartJobResponse>(jobResponse);

  return job.job_id;
}

export type PipelineStage = {
  state_name: string;
  label: string;
  function_name: string;
  status: "PENDING" | "RUNNING" | "SUCCEEDED" | "FAILED";
  started_at?: string | null;
  finished_at?: string | null;
  duration_ms?: number | null;
  error?: string | null;
  cause?: string | null;
};

export type JobDetails = Job & {
  execution_arn?: string;
  bucket?: string;
  progress_available?: boolean;
  progress_error?: string;
  execution_status?: string;
  execution_started_at?: string;
  execution_stopped_at?: string;

  pipeline?: PipelineStage[];

  workflow_output?: {
    stored?: boolean;
    bucket?: string;
    key?: string;
    content_type?: string;
    size_bytes?: number;
    message?: string;
  } | null;

  output_key?: string;
  result_url?: string | null;

  execution_error?: string | null;
  execution_cause?: string | null;
};

export async function fetchJobDetails(jobId: string): Promise<JobDetails> {
  const response = await fetch(
    getApiUrl(`/jobs/${encodeURIComponent(jobId)}`),
    {
      method: "GET",
      cache: "no-store",
    },
  );

  return parseResponse<JobDetails>(response);
}
