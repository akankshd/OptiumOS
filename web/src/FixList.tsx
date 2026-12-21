import { useMemo, useState } from "react";
import { day } from "./data";
import { Rails, STATUS_LABEL } from "./Rails";
import type { Current, Fix } from "./types";

export const SEVERITY_LABEL = { security: "Security", serious: "Serious", normal: "Normal" };

export function StatusMark({ status }: { status: Fix["status"] }) {
  return <span className={`status ${status}`}>{STATUS_LABEL[status]}</span>;
}

function Choice({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: Record<string, string>;
  onChange: (value: string) => void;
}) {
  return (
    <label>
      {label}
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        <option value="">All</option>
        {Object.entries(options).map(([key, name]) => (
          <option key={key} value={key}>
            {name}
          </option>
        ))}
      </select>
    </label>
  );
}

export function FixList({ current }: { current: Current }) {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [severity, setSeverity] = useState("");
  const [subsystem, setSubsystem] = useState("");
  const { counts, target } = current;

  const shown = useMemo(() => {
    const words = search.toLowerCase().trim();
    return current.fixes.filter(
      (fix) =>
        (!words || `${fix.subject} ${fix.sha} ${fix.cve ?? ""}`.toLowerCase().includes(words)) &&
        (!status || fix.status === status) &&
        (!severity || fix.severity === severity) &&
        (!subsystem || fix.subsystem === subsystem),
    );
  }, [current, search, status, severity, subsystem]);

  return (
    <>
      <h1>
        {counts.missing} fixes in mainline Linux have not reached {target.branch}
      </h1>
      <p className="lede">
        {counts.clean} merge cleanly and {counts.conflict} conflict
        {counts.error > 0 && `, and ${counts.error} could not be tested`}. Covers{" "}
        {current.subsystem.join(", ")} as of {day(target.date)}.
      </p>
      {current.used_fallback && (
        <p className="notice">
          The ChromeOS server was unreachable, so this uses the stable branch {target.branch}{" "}
          instead.
        </p>
      )}
      {current.fixes.length > 0 && <Rails fixes={current.fixes} target={target.branch} />}

      <form className="filters" onSubmit={(event) => event.preventDefault()}>
        <label className="search">
          Search
          <input
            type="search"
            value={search}
            placeholder="Subject, commit or CVE"
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>
        <Choice label="Status" value={status} options={STATUS_LABEL} onChange={setStatus} />
        <Choice label="Severity" value={severity} options={SEVERITY_LABEL} onChange={setSeverity} />
        <Choice
          label="Subsystem"
          value={subsystem}
          options={Object.fromEntries(current.subsystem.map((name) => [name, name]))}
          onChange={setSubsystem}
        />
      </form>
      <p role="status" className="count">
        Showing {shown.length} of {current.fixes.length}, most urgent first
      </p>
      {shown.length === 0 && (
        <p className="notice">
          {current.fixes.length === 0
            ? "No missing fixes were found."
            : "No fixes match. Clear the search or a filter to see more."}
        </p>
      )}
      <ol className="fixes">
        {shown.map((fix) => (
          <li key={fix.sha}>
            <a href={`#/fix/${fix.sha}`}>
              <span className="score" title="Urgency score">
                {fix.score}
              </span>
              <span className="subject">{fix.subject}</span>
              <span className="facts">
                <StatusMark status={fix.status} />
                <span className={`severity ${fix.severity}`}>{SEVERITY_LABEL[fix.severity]}</span>
                {fix.cve && <span>{fix.cve}</span>}
                <span>{day(fix.date)}</span>
              </span>
            </a>
          </li>
        ))}
      </ol>
      <p className="small">
        Clean means the text merged. It does not mean the fix is correct or that it compiles.
      </p>
    </>
  );
}
