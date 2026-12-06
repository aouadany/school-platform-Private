interface SpProgressBarProps {
  /** Fraction filled, 0..1 (clamped). */
  value: number;
  /** Accessible label for the bar. */
  label?: string;
}

/** Brand progress / mastery bar (design-system §3): teal→green gradient fill on a cool track. */
export function SpProgressBar({ value, label }: SpProgressBarProps) {
  const pct = Math.round(Math.max(0, Math.min(1, value)) * 100);
  return (
    <div
      className="sp-progress"
      role="progressbar"
      aria-valuenow={pct}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={label}
    >
      {/* inlineSize (logical width) so the fill grows from the inline-start edge in both LTR and RTL */}
      <div className="sp-progress__fill" style={{ inlineSize: `${pct}%` }} />
    </div>
  );
}
