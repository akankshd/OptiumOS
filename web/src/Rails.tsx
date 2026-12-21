import type { Fix, Status } from "./types";

const WIDTH = 1000;
const HEIGHT = 200;
const TOP = 30;
const BOTTOM = 150;

export const STATUS_LABEL: Record<Status, string> = {
  clean: "Clean",
  conflict: "Conflict",
  error: "Error",
};

/** Mainline on top, the ChromeOS branch below, and one broken link per missing fix. */
export function Rails({ fixes, target }: { fixes: Fix[]; target: string }) {
  const times = fixes.map((fix) => Date.parse(fix.date));
  const first = Math.min(...times);
  const span = Math.max(...times) - first || 1;
  const x = (time: number) => 20 + ((time - first) / span) * (WIDTH - 40);

  const years: number[] = [];
  const lastYear = new Date(first + span).getUTCFullYear();
  for (let y = new Date(first).getUTCFullYear() + 1; y <= lastYear; y++) years.push(y);

  return (
    <figure className="rails">
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-label={`${fixes.length} fixes in mainline that never reached ${target}, by date`}
      >
        {years.map((year) => (
          <g key={year} className="year">
            <line x1={x(Date.UTC(year, 0))} x2={x(Date.UTC(year, 0))} y1={TOP} y2={BOTTOM} />
            <text x={x(Date.UTC(year, 0))} y={HEIGHT - 8} textAnchor="middle">
              {year}
            </text>
          </g>
        ))}
        <line className="rail" x1="0" x2={WIDTH} y1={TOP} y2={TOP} />
        <line className="rail" x1="0" x2={WIDTH} y1={BOTTOM} y2={BOTTOM} />
        {fixes.map((fix) => (
          <a key={fix.sha} href={`#/fix/${fix.sha}`} tabIndex={-1} className={`link ${fix.status}`}>
            <title>{`${STATUS_LABEL[fix.status]}: ${fix.subject}`}</title>
            <line
              className="hit"
              x1={x(Date.parse(fix.date))}
              x2={x(Date.parse(fix.date))}
              y1={TOP}
              y2={BOTTOM}
            />
            <line
              className="drop"
              x1={x(Date.parse(fix.date))}
              x2={x(Date.parse(fix.date))}
              y1={TOP}
              y2={fix.status === "clean" ? BOTTOM - 14 : (TOP + BOTTOM) / 2}
            />
            <circle cx={x(Date.parse(fix.date))} cy={TOP} r="5" />
          </a>
        ))}
      </svg>
      <figcaption>
        <span>Top line: mainline Linux. Bottom line: {target}.</span>
        <span className="key clean">Clean, nearly reaches the target</span>
        <span className="key conflict">Conflict, stops halfway</span>
      </figcaption>
    </figure>
  );
}
