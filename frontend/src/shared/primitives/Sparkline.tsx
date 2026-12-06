/** A tiny inline-SVG trend line (program 6.2/6.4 shared primitive). Points are 0..100 values in time
 *  order; renders a teal polyline with a dot on the latest. No chart library — self-contained SVG.
 *  Time reads left→right (a chart convention kept even under RTL); an aria-label carries the meaning
 *  for screen readers. Reused by the teacher class-stats growth and the student progression views.
 *
 *  A `null` point means "this period exists but its value is withheld" (program 6.3: a month below the
 *  disclosure floors). It is rendered as a VISIBLE BREAK — the line stops, and a dashed vertical marker
 *  stands in the gap — never as a shorter line and never as zero.
 *
 *  Both alternatives are actively misleading, which is why the marker exists rather than just a broken
 *  polyline. Dropping the point entirely leaves no trace at all: this chart has no time axis and spaces
 *  points by ARRAY INDEX, so the survivors would re-spread across the full width and the line would be
 *  redrawn as though the remaining periods were adjacent — inventing a trend shape. And coercing the
 *  null to 0 would read as "mastery collapsed that month", the worst misreading available. */
export function Sparkline({
  points,
  width = 140,
  height = 36,
  ariaLabel,
}: {
  points: (number | null)[];
  width?: number;
  height?: number;
  ariaLabel?: string;
}) {
  if (points.length === 0) return null;
  const n = points.length;
  const dx = n > 1 ? width / (n - 1) : 0;
  // y maps 0..100 → bottom..top, with a little padding so the stroke isn't clipped.
  const pad = 3;
  const y = (v: number) => pad + (1 - Math.max(0, Math.min(100, v)) / 100) * (height - 2 * pad);
  const xOf = (i: number) => (n > 1 ? i * dx : width / 2);

  // Contiguous runs of real values. A gap splits the line instead of interpolating across it.
  const runs: Array<Array<readonly [number, number]>> = [];
  let run: Array<readonly [number, number]> = [];
  const gaps: number[] = [];
  points.forEach((p, i) => {
    if (p == null) {
      gaps.push(xOf(i));
      if (run.length) runs.push(run);
      run = [];
      return;
    }
    run.push([xOf(i), y(p)] as const);
  });
  if (run.length) runs.push(run);

  const lastRun = runs[runs.length - 1];
  const latest = lastRun?.[lastRun.length - 1];

  return (
    <svg
      className="sp-sparkline"
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label={ariaLabel}
      preserveAspectRatio="none"
    >
      {/* Withheld periods: a dashed vertical marker, so the break is something a viewer NOTICES
          rather than merely an absence they would have to infer. */}
      {gaps.map((gx, k) => (
        <line
          key={`gap-${k}`}
          className="sp-sparkline__gap"
          x1={gx.toFixed(1)}
          x2={gx.toFixed(1)}
          y1={pad}
          y2={height - pad}
          stroke="var(--sp-muted)"
          strokeWidth="1.5"
          strokeDasharray="2 2"
        />
      ))}
      {runs.map((r, k) =>
        r.length === 1 ? (
          <circle key={`seg-${k}`} cx={r[0][0].toFixed(1)} cy={r[0][1].toFixed(1)} r="2"
                  fill="var(--sp-teal)" />
        ) : (
          <polyline
            key={`seg-${k}`}
            points={r.map(([x, yy]) => `${x.toFixed(1)},${yy.toFixed(1)}`).join(" ")}
            fill="none"
            stroke="var(--sp-teal)"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        ),
      )}
      {latest && (
        <circle cx={latest[0].toFixed(1)} cy={latest[1].toFixed(1)} r="2.75" fill="var(--sp-teal)" />
      )}
    </svg>
  );
}
