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
export type EstimatorRequest = {
  image_size: "small" | "medium" | "large";

  memory_configuration: {
    validate: number;
    resize: number;
    watermark: number;
    store: number;
  };

  images_per_workload: number;
  monthly_workloads: number;

  cold_start_mode: "warm" | "observed_mix" | "cold";
};

export type EstimatorFunctionPrediction = {
  label: string;
  function_name: string;
  memory_mb: number;
  predicted_duration_ms: number;
  observed_median_billed_duration_ms: number;
  estimated_lambda_cost_usd: number;
};

export type EstimatorResponse = {
  input: EstimatorRequest;

  sample_image: {
    image_key: string;
    filename: string;
    size_kb: number;
    width: number;
    height: number;
    format: string;
  };

  function_predictions: EstimatorFunctionPrediction[];

  predictions: {
    handler_duration_ms: number;
    orchestration_overhead_ms: number;
    warm_workflow_ms: number;
    observed_mix_workflow_ms: number;
    cold_workflow_ms: number;
    selected_workflow_ms: number;
    selected_workload_ms: number;
  };

  costs: {
    lambda_per_image_usd: number;
    step_functions_per_image_usd: number;
    total_per_image_usd: number;
    total_per_workload_usd: number;
    monthly_image_executions: number;
    monthly_lambda_cost_usd: number;
    monthly_step_functions_cost_usd: number;
    estimated_monthly_cost_usd: number;
  };

  cold_start_evidence: {
    workflows_with_reported_init: number;
    workflows_observed: number;
    reported_init_workflow_share: number;
    mean_reported_init_ms_when_present: number;
    median_reported_init_ms_when_present: number;
    expected_init_adjustment_ms: number;

    selected_memory_init_observations: {
      label: string;
      memory_mb: number;
      observations: number;
      mean_init_ms: number;
      median_init_ms: number;
    }[];
  };

  model_evidence: {
    matched_experimental_images: number;
    memory_configurations_tested: number;
    workflow_overhead_observations: number;
    workflow_overhead_median_ms: number;
    step_functions_transitions_per_image: number;
  };

  assumptions: string[];
};

export async function estimateWorkload(
  request: EstimatorRequest,
): Promise<EstimatorResponse> {
  const response = await fetch(getApiUrl("/estimate"), {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(request),
  });

  return parseResponse<EstimatorResponse>(response);
}
export type OptimizationObjective =
  | "fastest_within_budget"
  | "cheapest_under_latency"
  | "balanced";

export type OptimizationRequest = {
  image_size: "small" | "medium" | "large";
  monthly_images: number;
  cold_start_mode: "warm" | "observed_mix" | "cold";
  monthly_budget_usd: number;
  objective: OptimizationObjective;
  max_workflow_latency_ms?: number;
};

export type OptimizationCandidate = {
  memory_configuration: {
    validate: number;
    resize: number;
    watermark: number;
    store: number;
  };

  predicted_workflow_ms: number;
  predicted_workload_ms: number;
  estimated_per_image_cost_usd: number;
  estimated_monthly_cost_usd: number;
  monthly_lambda_cost_usd: number;
  monthly_step_functions_cost_usd: number;
  normalized_latency_score?: number;
  normalized_cost_score?: number;
  balanced_score?: number;
};

export type OptimizationResponse = {
  input: {
    image_size: "small" | "medium" | "large";
    monthly_images: number;
    cold_start_mode: "warm" | "observed_mix" | "cold";
    monthly_budget_usd: number;
    objective: OptimizationObjective;
    max_workflow_latency_ms: number | null;
  };
  objective_key: OptimizationObjective;
  objective: string;
  selection_explanation: string;
  feasible: boolean;
  evaluated_configurations: number;
  feasible_configuration_count: number;

  constraints: {
    monthly_budget_usd: number;
    max_workflow_latency_ms: number | null;
  };

  recommended_configuration: OptimizationCandidate | null;
  cheapest_feasible_configuration: OptimizationCandidate | null;
  fastest_feasible_configuration: OptimizationCandidate | null;
  fastest_overall_configuration: OptimizationCandidate;
  cheapest_overall_configuration: OptimizationCandidate;

  feasible_configurations: OptimizationCandidate[];
  pareto_frontier: OptimizationCandidate[];

  assumptions: string[];
};

export async function optimizeUnderBudget(
  request: OptimizationRequest,
): Promise<OptimizationResponse> {
  const response = await fetch(getApiUrl("/optimize"), {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(request),
  });

  return parseResponse<OptimizationResponse>(response);
}


// Actual AWS cost-validation report served by the backend from the latest
// S3 report. Actual values remain null until tagged Cost Explorer rows exist.
export type CostValidationResponse = {
  status: "pending" | "available";
  message: string;
  updated_at: string | null;
  report_key?: string;
  period: {
    start_inclusive: string;
    end_exclusive: string;
    region: string;
  } | null;
  attribution?: {
    tag_key?: string;
    tag_value?: string;
    state_machine_arn?: string;
  } | null;
  workload: {
    workflow_executions: number;
    execution_status_counts?: Record<string, number>;
    images_per_execution?: number;
    image_size_sample?: string;
    cold_start_mode?: string;
    memory_configuration_mb?: Record<string, number>;
  } | null;
  predicted_model_cost_usd: {
    lambda: number;
    step_functions: number;
    total: number;
  } | null;
  aws_cost_explorer_unblended_cost_usd: {
    lambda: number;
    step_functions: number;
    total_tagged: number;
  } | null;
  absolute_percentage_error_vs_model_percent: {
    lambda: number | null;
    step_functions: number | null;
    total: number | null;
  } | null;
  latest_image_prediction?: {
    status: "available" | "pending" | "unavailable";
    message: string;
    detail?: string;
    job_id?: string;
    filename?: string;
    input_key?: string;
    processed_at?: string;
    image?: {
      size_bytes: number;
      size_kb: number;
      width: number | null;
      height: number | null;
      format: string;
    };
    model_match?: {
      image_size: "small" | "medium" | "large";
      reference_filename: string;
      reference_size_kb: number;
      selection_basis: string;
    };
    memory_configuration_mb?: Record<string, number>;
    predicted_cost_usd?: {
      lambda: number;
      step_functions: number;
      total: number;
    };
    predicted_workflow_ms?: number;
    cold_start_mode?: string;
    assumptions?: string[];
  };
  usage_by_service_and_usage_type: Array<{
    date: string;
    service: string;
    usage_type: string;
    unblended_cost_usd: number;
    cost_unit: string;
    usage_quantity: number;
    usage_unit: string;
  }>;
  limitations?: string[];
};

export async function fetchCostValidation(): Promise<CostValidationResponse> {
  const response = await fetch(getApiUrl("/cost-validation"), {
    method: "GET",
    cache: "no-store",
  });

  return parseResponse<CostValidationResponse>(response);
}
