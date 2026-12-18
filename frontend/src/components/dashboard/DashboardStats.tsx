import type { Job } from "@/lib/api";

type Props = {
  jobs: Job[];
};

export default function DashboardStats({ jobs }: Props) {
  const successful = jobs.filter(
    (job) => job.status === "SUCCEEDED"
  ).length;

  const running = jobs.filter(
    (job) => job.status === "RUNNING"
  ).length;

  const failed = jobs.filter(
    (job) =>
      ["FAILED", "TIMED_OUT", "ABORTED"].includes(job.status)
  ).length;

  const statistics = [
    {
      label: "Total runs",
      value: jobs.length,
      className: "",
    },
    {
      label: "Successful",
      value: successful,
      className: "green-text",
    },
    {
      label: "Running",
      value: running,
      className: "",
    },
    {
      label: "Failed",
      value: failed,
      className: "red-text",
    },
  ];

  return (
    <section className="route-statistics dashboard-statistics">
      {statistics.map((item) => (
        <div key={item.label}>
          <span>{item.label}</span>
          <strong className={item.className}>
            {item.value}
          </strong>
        </div>
      ))}
    </section>
  );
}
