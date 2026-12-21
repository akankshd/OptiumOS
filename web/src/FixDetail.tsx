import { useState } from "react";
import { Ask } from "./Ask";
import { commitUrl, day, type Loaded, SIGNAL_NAMES } from "./data";
import { SEVERITY_LABEL, StatusMark } from "./FixList";
import type { Build, Current, Explanations, Fix, Summaries } from "./types";

function CopyCommand({ command }: { command: string }) {
  const [result, setResult] = useState("");
  const copy = () =>
    navigator.clipboard.writeText(command).then(
      () => setResult("Copied"),
      () => setResult("Copy failed. Select the command and copy it by hand."),
    );
  return (
    <div className="command">
      <code>{command}</code>
      <button type="button" onClick={copy}>
        Copy command
      </button>
      <span role="status">{result}</span>
    </div>
  );
}

/** Colours diff and conflict lines. React escapes the text itself. */
export function Code({ text }: { text: string }) {
  const kind = (line: string) => {
    if (/^(<{7}|={7}|>{7}|\|{7})/.test(line)) return "marker";
    if (line.startsWith("+")) return "added";
    if (line.startsWith("-")) return "removed";
    return "";
  };
  return (
    <pre tabIndex={0}>
      {text.split("\n").map((line, index) => (
        <span key={index} className={kind(line)}>
          {line}
          {"\n"}
        </span>
      ))}
    </pre>
  );
}

export function FixDetail({
  fix,
  current,
  explanations,
  build,
  summaries,
}: {
  fix: Fix;
  current: Current;
  explanations: Loaded<Explanations>;
  build: Build | null;
  summaries: Summaries | null;
}) {
  const explanation =
    explanations.state === "ready"
      ? explanations.data.explanations.find((e) => e.sha === fix.sha && e.kind === "current")
      : undefined;
  const summary = summaries?.summaries[fix.sha];
  const compiled = build?.results.find((result) => result.sha === fix.sha);
  const subjects = new Map(current.fixes.map((f) => [f.sha, f.subject]));

  return (
    <article className="detail">
      <p>
        <a href="#/">All missing fixes</a>
      </p>
      <h1>{fix.subject}</h1>
      <p className="facts">
        <StatusMark status={fix.status} />
        <span className={`severity ${fix.severity}`}>{SEVERITY_LABEL[fix.severity]}</span>
        {fix.cve && <span>{fix.cve}</span>}
        <span>
          Rank {fix.rank} of {current.fixes.length}
        </span>
      </p>
      <p>
        By {fix.author}, {day(fix.date)}. Changes {fix.changed_lines} lines in {fix.files.length}{" "}
        {fix.files.length === 1 ? "file" : "files"}. Listed because {fix.reason}.{" "}
        <a href={commitUrl(fix.sha)}>View the original commit</a>
      </p>
      <CopyCommand command={`git cherry-pick -x ${fix.sha}`} />
      {fix.status === "clean" && (
        <p className="small">
          Clean means the text merged. It does not mean the fix is correct or that it compiles.
        </p>
      )}
      {compiled && (
        <p>
          Build check: {compiled.status}. {compiled.detail}
        </p>
      )}
      {fix.error && <p className="notice">The test could not run: {fix.error}</p>}

      {summary && (
        <section>
          <h2>In plain English</h2>
          <p>{summary.what}</p>
          <p>{summary.risk}</p>
          <p className="small">
            {summaries.label}. Written by {summaries.model} from the commit message.
          </p>
        </section>
      )}

      <Ask key={fix.sha} sha={fix.sha} />

      <section>
        <h2>Why it scores {fix.score}</h2>
        <table>
          <tbody>
            {Object.entries(fix.breakdown).map(([name, points]) => (
              <tr key={name} className={points ? "" : "absent"}>
                <th scope="row">{SIGNAL_NAMES[name] ?? name}</th>
                <td className="number">{points ? `+${points}` : "0"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {fix.prerequisites.length > 0 && (
        <section>
          <h2>Fixes that may be needed first</h2>
          <p>These earlier missing fixes touch the same conflicting files.</p>
          <ul>
            {fix.prerequisites.map((sha) => (
              <li key={sha}>
                <a href={`#/fix/${sha}`}>{subjects.get(sha) ?? sha.slice(0, 12)}</a>
              </li>
            ))}
          </ul>
        </section>
      )}

      {fix.status === "conflict" && (
        <section>
          <h2>Conflicts</h2>
          {fix.conflict_files.map((name) => (
            <div key={name}>
              <h3>{name}</h3>
              {fix.hunks[name] ? (
                <Code text={fix.hunks[name]} />
              ) : (
                <p>This file was deleted or does not exist on one side.</p>
              )}
            </div>
          ))}
        </section>
      )}

      {fix.status === "conflict" && (
        <section>
          <h2>AI explanation</h2>
          {!explanation && <p>No explanation was generated for this conflict.</p>}
          {explanation && (
            <>
              <p className="notice">
                {explanation.label}. Written by {explanation.model}.
              </p>
              {explanation.error ? (
                <p>The answer was rejected: {explanation.error}</p>
              ) : (
                <>
                  <p>{explanation.why_it_conflicts}</p>
                  <p>What to check: {explanation.risks}</p>
                  <p>Model's stated confidence: {explanation.confidence}</p>
                  {explanation.suggested_change ? (
                    <>
                      <p>
                        Suggested change, which{" "}
                        {explanation.diff_applies ? "applies" : "does not apply"} to the target:
                      </p>
                      <Code text={explanation.suggested_change} />
                    </>
                  ) : (
                    <p>The model did not suggest a change.</p>
                  )}
                </>
              )}
            </>
          )}
        </section>
      )}

      <section>
        <h2>Commit message</h2>
        <pre className="message" tabIndex={0}>
          {fix.message}
        </pre>
      </section>
    </article>
  );
}
