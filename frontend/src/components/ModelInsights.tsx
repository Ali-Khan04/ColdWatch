import {
  Activity,
  BarChart3,
  Clock3,
  Cpu,
} from "lucide-react";

export default function ModelInsights() {
  return (
    <section className="model-insights" id="model-insights">

      <div className="section-heading">
        <div>
          <h2>Research model findings</h2>

          <p>
            Results from the measured image dataset and offline
            prediction experiments.
          </p>
        </div>
      </div>

      <div className="model-grid">

        <article className="model-card">

          <div className="model-card-heading">
            <BarChart3 size={18} />
            <span>LOIO duration prediction</span>
          </div>

          <strong className="model-primary-value">
            61.79 <small>ms</small>
          </strong>

          <p>
            Mean absolute error of the Ridge image-feature model.
          </p>

          <div className="model-metrics">
            <div>
              <span>RMSE</span>
              <strong>72.80 ms</strong>
            </div>

            <div>
              <span>MAPE</span>
              <strong>5.33%</strong>
            </div>

            <div>
              <span>R²</span>
              <strong>0.661</strong>
            </div>
          </div>

          <div className="model-footnote">
            Validated on 37 held-out images using leave-one-image-out
            validation.
          </div>

        </article>


        <article className="model-card">

          <div className="model-card-heading">
            <Cpu size={18} />
            <span>Memory configuration optimizer</span>
          </div>

          <strong className="model-primary-value">
            24 <small>configurations</small>
          </strong>

          <p>
            Analytical comparison of the available Lambda memory
            combinations.
          </p>

          <div className="configuration-result">
            <span>Fastest predicted</span>
            <strong>512 / 512 / 512 / 512 MB</strong>
            <small>1,106.38 ms mean predicted workflow time</small>
          </div>

          <div className="configuration-result">
            <span>Lowest estimated cost</span>
            <strong>256 / 384 / 384 / 384 MB</strong>
            <small>1,273.98 ms mean predicted workflow time</small>
          </div>

          <div className="model-footnote">
            Predictions use a three-image complete-case subset.
            These are analytical estimates, not 24 separate AWS
            end-to-end tests.
          </div>

        </article>


        <article className="model-card">

          <div className="model-card-heading">
            <Clock3 size={18} />
            <span>Cold-start analysis</span>
          </div>

          <strong className="model-primary-value">
            12 <small>/ 154 workflows</small>
          </strong>

          <p>
            Workflows with at least one explicitly reported
            Lambda initialization duration.
          </p>

          <div className="model-metrics">
            <div>
              <span>Init invocations</span>
              <strong>33</strong>
            </div>

            <div>
              <span>Median init sum</span>
              <strong>2.24 s</strong>
            </div>

            <div>
              <span>Warm orchestration residual</span>
              <strong>548 ms</strong>
            </div>
          </div>

          <div className="model-footnote">
            No reported Init Duration does not prove an invocation
            was warm.
          </div>

        </article>

      </div>

      <div className="model-disclaimer">
        <Activity size={15} />

        These are historical research findings. They are not
        per-upload inference results or predictions for the
        currently selected execution.
      </div>

    </section>
  );
}
