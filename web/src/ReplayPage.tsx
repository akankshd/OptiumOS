import { Show } from "./App";
import { type Loaded, percent, SIGNAL_NAMES } from "./data";
import type { Explanations, Method, Replay, Scores, Summary, Tuning } from "./types";

const METHODS: Record<Method, string> = {
  optiumos: "OptiumOS ranking",
  cc_stable_first: "Cc: stable first",
  newest_first: "Newest first",
  random: "Random order",
};
const METRICS: Record<keyof Scores, string> = {
  precision_at_10: "Top 10",
  precision_at_25: "Top 25",
  precision_at_50: "Top 50",
  recall_at_50: "Found in top 50",
};
const RECALL_NAMES: Record<string, string> = {
  all_ages_any_commit: "Every backport, any age",
  all_ages_with_fixes_tag: "Any age, with a Fixes: tag",
  last_90_days_any_commit: "Reached mainline in the last 90 days",
  last_90_days_with_fixes_tag: "Last 90 days, with a Fixes: tag",
};

function ScoreTable({ rows }: { rows: [string, Scores, boolean][] }) {
  return (
    <div className="scroll">
      <table className="scores">
        <thead>
          <tr>
            <th scope="col">Order</th>
            {Object.values(METRICS).map((name) => (
              <th scope="col" key={name}>
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(([name, scores, ours]) => (
            <tr key={name} className={ours ? "ours" : ""}>
              <th scope="row">{name}</th>
              {(Object.keys(METRICS) as (keyof Scores)[]).map((metric) => (
                <td key={metric}>
                  {percent(scores[metric])}
                  <span className="bar" style={{ width: `${(scores[metric] ?? 0) * 100}%` }} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Results({ summary, replay }: { summary: Summary; replay: Replay }) {
  const recall = summary.finder_recall.all_ages_any_commit;
  const best = summary.scores.optiumos.precision_at_10 ?? 0;
  const baseline = summary.scores.cc_stable_first.precision_at_10 ?? 0;
  const verdict = best > baseline ? "beats" : best === baseline ? "ties with" : "does not beat";
  return (
    <>
      <h1>Would it have found what engineers fixed next?</h1>
      <p className="lede">
        The tool was rewound to {summary.dates.length} past dates, from {summary.dates[0]} to{" "}
        {summary.dates.at(-1)}, and saw only what was known on each one. Its lists were then
        compared with the fixes that reached {replay.target.branch} in the next 180 days. In the
        top 10, the ranking {verdict} putting Cc: stable commits first
        {best !== baseline && `, by ${(Math.abs(best - baseline) * 100).toFixed(1)} points`}.
      </p>

      <section>
        <h2>Ranking compared with simple orders</h2>
        <p>
          Share of the top picks that were really backported, and share of all listed backports
          found in the top 50.
        </p>
        <ScoreTable
          rows={(Object.keys(METHODS) as Method[]).map((method) => [
            METHODS[method],
            summary.scores[method],
            method === "optiumos",
          ])}
        />
        <p className="small">
          A fix that was never backported is not always a wrong pick, so the top 10, 25 and 50
          numbers are lower bounds. Some dates list fewer than 50 fixes. There, every order has the
          same top 50.
        </p>
      </section>

      <section>
        <h2>How many real backports were listed</h2>
        <p>
          Of all {recall?.total} backports, the tool listed {recall?.listed} (
          {percent(recall?.recall)}). It only looks at fixes with a Fixes: tag from the last 90
          days, so narrower groups score higher.
        </p>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Backports counted</th>
                <th scope="col">Listed</th>
                <th scope="col">Total</th>
                <th scope="col">Recall</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(summary.finder_recall).map(([name, row]) => (
                <tr key={name}>
                  <th scope="row">{RECALL_NAMES[name] ?? name}</th>
                  <td>{row.listed}</td>
                  <td>{row.total}</td>
                  <td>{percent(row.recall)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section>
        <h2>How the backports arrived</h2>
        <p>
          {summary.routes.stable_merge} came through a stable merge and{" "}
          {summary.routes.individual_pick} were picked individually. The same fix can count on more
          than one date: {summary.unique_backported} are unique. Bulk stable merges are not
          individual judgements, so they say less about which fixes engineers found urgent.
        </p>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Date</th>
                <th scope="col">Listed</th>
                <th scope="col">Backported</th>
                <th scope="col">Stable merge</th>
                <th scope="col">Individual</th>
              </tr>
            </thead>
            <tbody>
              {replay.dates.map((date) => (
                <tr key={date.date}>
                  <th scope="row">{date.date}</th>
                  <td>{date.listed}</td>
                  <td>{date.backported}</td>
                  <td>{date.routes.stable_merge}</td>
                  <td>{date.routes.individual_pick}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section>
        <h2>Clean merges compared with the engineer's version</h2>
        <p>
          {summary.clean_prediction.matched} of {summary.clean_prediction.checked} automatic merges
          made exactly the same change ({percent(summary.clean_prediction.rate)}).
        </p>
      </section>

      <section>
        <h2>Limits</h2>
        <ul>
          <li>Engineers' choices stand in for importance. They are not perfect truth.</li>
          <li>Results from {replay.subsystem.join(", ")} may not carry over to other code.</li>
          <li>Neighbouring dates overlap, so they are not independent measurements.</li>
        </ul>
      </section>
    </>
  );
}

function TuningResults({ tuning }: { tuning: Tuning }) {
  const { tuned, default: original } = tuning.later_dates;
  if (!tuned.dates.length) return <p className="notice">Not enough later dates to test.</p>;
  return (
    <>
      <p>
        Weights were tuned on the earlier dates only, then tested on {tuned.dates.length} later ones
        ({tuned.dates[0]} to {tuned.dates.at(-1)}).
      </p>
      <ScoreTable
        rows={[
          ["Tuned weights", tuned.scores.optiumos, true],
          ["Original weights", original.scores.optiumos, false],
          [METHODS.cc_stable_first, tuned.scores.cc_stable_first, false],
          [METHODS.newest_first, tuned.scores.newest_first, false],
          [METHODS.random, tuned.scores.random, false],
        ]}
      />
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Signal</th>
              <th scope="col">Original</th>
              <th scope="col">Tuned</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(tuning.default_weights).map(([name, weight]) => (
              <tr key={name}>
                <th scope="row">{SIGNAL_NAMES[name] ?? name}</th>
                <td>{weight}</td>
                <td>{tuning.tuned_weights[name]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function ExplanationResults({ data }: { data: Explanations }) {
  const names: Record<string, string> = {
    before_training_cutoff: `Up to ${data.training_cutoff}`,
    after_training_cutoff: `After ${data.training_cutoff}`,
  };
  return (
    <>
      <p>
        {data.model} may have seen older fixes during training, so newer fixes are the fairer test.
        Similarity compares changed lines with the engineer's backport. The last column scores the
        original fix, copied without any changes, so the AI only adds value where it beats that.
        These answers have not been reviewed by a person.
      </p>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Fix date</th>
              <th scope="col">Conflicts</th>
              <th scope="col">Valid answers</th>
              <th scope="col">Diffs that apply</th>
              <th scope="col">AI similarity</th>
              <th scope="col">Original fix similarity</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(data.groups).map(([name, group]) => (
              <tr key={name}>
                <th scope="row">{names[name] ?? name}</th>
                <td>{group.conflicts}</td>
                <td>{group.valid_answers}</td>
                <td>
                  {group.diffs_that_apply} of {group.suggested_diffs}
                </td>
                <td>
                  {percent(group.mean_similarity)}
                  {group.compared_with_engineer > 0 && ` (${group.compared_with_engineer} compared)`}
                </td>
                <td>{percent(group.mean_original_similarity)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export function ReplayPage({
  replay,
  tuning,
  explanations,
}: {
  replay: Loaded<Replay>;
  tuning: Loaded<Tuning>;
  explanations: Loaded<Explanations>;
}) {
  return (
    <>
      <Show result={replay} command="optiumos replay">
        {(data) =>
          data.dates.length ? (
            <Results summary={data.summary} replay={data} />
          ) : (
            <p className="notice">The replay ran, but no dates could be scored.</p>
          )
        }
      </Show>
      <section>
        <h2>Tuned weights on later dates</h2>
        <Show result={tuning} command="optiumos tune">
          {(data) => <TuningResults tuning={data} />}
        </Show>
      </section>
      <section>
        <h2>AI explanations of conflicts</h2>
        <Show result={explanations} command="optiumos explain">
          {(data) => <ExplanationResults data={data} />}
        </Show>
      </section>
    </>
  );
}
