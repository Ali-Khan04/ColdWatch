import Link from "next/link";

import {
  ArrowLeft,
  BrainCircuit,
  ChartNoAxesCombined,
  Clock3,
  Cpu,
  Info,
  Target,
} from "lucide-react";
import RouteShell from "@/components/RouteShell";

export default function ResearchPage() {
  return (
    <RouteShell>
      <main className="route-container">
        <Link href="/" className="back-link">
          <ArrowLeft size={18} />
          Back to overview
        </Link>

        <div className="route-heading">
          <div>
            <div className="route-breadcrumb">Workspace / Research</div>

            <h1>Research and model analysis</h1>

            <p>
              Historical performance predictions, memory optimization,
              validation and cold-start observations.
            </p>
          </div>
        </div>

        <section className="research-notice">
          <Info size={20} />

          <p>
            The results on this page come from completed offline research
            experiments. They are not new predictions generated for the
            currently uploaded image.
          </p>
        </section>

        <section className="research-section">
          <div className="research-section-title">
            <div>
              <h2>Image-feature duration prediction</h2>
              <p>
                Ridge regression evaluated using leave-one-image-out validation.
              </p>
            </div>
            <BrainCircuit size={23} />
          </div>

          <div className="research-hero-metrics">
            <div>
              <span>Mean absolute error</span>
              <strong>
                61.79 <small>ms</small>
              </strong>
            </div>

            <div>
              <span>Root mean squared error</span>
              <strong>
                72.80 <small>ms</small>
              </strong>
            </div>

            <div>
              <span>Mean absolute percentage error</span>
              <strong>
                5.33<small>%</small>
              </strong>
            </div>

            <div>
              <span>Coefficient of determination</span>
              <strong>0.661</strong>
            </div>
          </div>

          <div className="research-table-wrap">
            <table className="large-table">
              <thead>
                <tr>
                  <th>MODEL</th>
                  <th>IMAGES</th>
                  <th>MAE</th>
                  <th>RMSE</th>
                  <th>MAPE</th>
                  <th>R²</th>
                </tr>
              </thead>

              <tbody>
                <tr>
                  <td>Training mean baseline</td>
                  <td>37</td>
                  <td>113.39 ms</td>
                  <td>128.44 ms</td>
                  <td>9.57%</td>
                  <td>-0.056</td>
                </tr>

                <tr>
                  <td>Training median baseline</td>
                  <td>37</td>
                  <td>111.00 ms</td>
                  <td>128.89 ms</td>
                  <td>9.20%</td>
                  <td>-0.064</td>
                </tr>

                <tr className="highlight-row">
                  <td>
                    <strong>Ridge image features</strong>
                  </td>
                  <td>37</td>
                  <td>
                    <strong>61.79 ms</strong>
                  </td>
                  <td>
                    <strong>72.80 ms</strong>
                  </td>
                  <td>
                    <strong>5.33%</strong>
                  </td>
                  <td>
                    <strong>0.661</strong>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <p className="research-footnote">
            Each complete image was held out in turn. Preprocessing and
            regression were fitted using only the remaining images. This is
            image-level validation, not a separate independently collected test
            dataset.
          </p>
        </section>

        <section className="research-section">
          <div className="research-section-title">
            <div>
              <h2>Memory configuration optimizer</h2>
              <p>
                Comparison of predicted workflow duration and estimated cost.
              </p>
            </div>
            <Cpu size={23} />
          </div>

          <div className="optimizer-comparison">
            <div className="optimizer-result">
              <span>FASTEST PREDICTED CONFIGURATION</span>

              <h3>1,106.38 ms</h3>

              <p>Mean predicted workflow duration</p>

              <div className="memory-configuration">
                <div>
                  <span>Validate</span>
                  <strong>512 MB</strong>
                </div>
                <div>
                  <span>Resize</span>
                  <strong>512 MB</strong>
                </div>
                <div>
                  <span>Watermark</span>
                  <strong>512 MB</strong>
                </div>
                <div>
                  <span>Store</span>
                  <strong>512 MB</strong>
                </div>
              </div>
            </div>

            <div className="optimizer-result">
              <span>LOWEST ESTIMATED COST CONFIGURATION</span>

              <h3>1,273.98 ms</h3>

              <p>Mean predicted workflow duration</p>

              <div className="memory-configuration">
                <div>
                  <span>Validate</span>
                  <strong>256 MB</strong>
                </div>
                <div>
                  <span>Resize</span>
                  <strong>384 MB</strong>
                </div>
                <div>
                  <span>Watermark</span>
                  <strong>384 MB</strong>
                </div>
                <div>
                  <span>Store</span>
                  <strong>384 MB</strong>
                </div>
              </div>
            </div>
          </div>

          <p className="research-footnote">
            These are model estimates over a common three-image subset with
            direct measurements for all required memory combinations. The 24
            configurations were not all independently run as complete AWS
            workflows. The listed durations are not cost amounts.
          </p>
        </section>

        <section className="research-section">
          <div className="research-section-title">
            <div>
              <h2>Cold-start analysis</h2>
              <p>
                Observed Lambda initialization behaviour from historical
                executions.
              </p>
            </div>
            <Clock3 size={23} />
          </div>

          <div className="research-hero-metrics cold-metrics">
            <div>
              <span>Successful workflows analyzed</span>
              <strong>154</strong>
            </div>

            <div>
              <span>Workflows with reported initialization</span>
              <strong>12</strong>
            </div>

            <div>
              <span>Lambda init observations</span>
              <strong>33</strong>
            </div>

            <div>
              <span>Median init sum per cold workflow</span>
              <strong>
                2.24 <small>s</small>
              </strong>
            </div>
          </div>

          <div className="cold-start-detail">
            <div>
              <Target size={20} />
              <span>Median warm orchestration residual</span>
              <strong>547.78 ms</strong>
            </div>

            <p>
              The initialization-aware diagnostic prediction combines handler
              durations, the warm orchestration residual and explicitly reported
              initialization durations.
            </p>
          </div>

          <p className="research-footnote">
            No reported Init Duration does not establish that an execution
            environment was warm. The cold-start sample is small and
            heterogeneous, so these findings are descriptive rather than stable
            population estimates.
          </p>
        </section>

        <section className="research-section">
          <h2>Interpretation and limitations</h2>

          <ul className="research-limitations">
            <li>
              The image-feature model is validated on the measured 37-image
              dataset.
            </li>
            <li>
              The ordinary-duration model excludes executions with reported
              initialization.
            </li>
            <li>
              Memory optimization uses matched images and measured
              configurations, without filling missing measurements using global
              averages.
            </li>
            <li>
              Estimated costs exclude S3, CloudWatch Logs, data transfer, taxes
              and account-specific discounts.
            </li>
            <li>
              Historical model accuracy should not be presented as a per-upload
              prediction until a fitted model is deployed as an inference
              endpoint.
            </li>
          </ul>
        </section>
      </main>
    </RouteShell>
  );
}
