import CostValidationPanel from "./CostValidationPanel";

export default function ValidatorPage() {
  return (
    <main className="route-container estimator-container">
      <div className="route-heading">
        <div>
          <div className="route-breadcrumb">Workspace / Cost validator</div>
          <h1>Cost validator</h1>
          <p>
            Follows your latest successfully processed image automatically and compares
            predictions with the collected AWS billing report.
          </p>
        </div>
      </div>
      <CostValidationPanel />
    </main>
  );
}
