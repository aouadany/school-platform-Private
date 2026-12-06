import { useRef, type KeyboardEvent, type ReactNode } from "react";

import { CheckIcon } from "../icons";

export interface SpSegmentOption<V extends string | number> {
  value: V;
  label: ReactNode;
  disabled?: boolean;
  /** Shown on hover, e.g. why an option is greyed out. */
  title?: string;
}

/** A small one-of-N choice (design V3), e.g. "3 / 2 per misconception" or "All / Prior / Unit". A radio group: one
 *  Tab stop, arrow keys move AND select (skipping disabled options), Home/End jump. The chosen segment shows a tick as
 *  well as its fill, so the state never rests on colour alone. */
export function SpSegmented<V extends string | number>({
  options,
  value,
  onChange,
  ariaLabel,
  ariaLabelledby,
  testId,
}: {
  options: SpSegmentOption<V>[];
  value: V;
  onChange: (v: V) => void;
  ariaLabel?: string;
  ariaLabelledby?: string;
  testId?: string;
}) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const enabled = options.map((o, i) => (o.disabled ? -1 : i)).filter((i) => i >= 0);
  const current = options.findIndex((o) => o.value === value);
  // The Tab stop: the chosen option, or the first enabled one when the chosen one is missing/disabled.
  const tabStop = current >= 0 && !options[current].disabled ? current : enabled[0] ?? -1;

  const move = (e: KeyboardEvent<HTMLButtonElement>, from: number) => {
    if (!enabled.length) return;
    const pos = enabled.indexOf(from);
    // In RTL the visual order flips, so ArrowRight means "previous".
    const rtl = (e.currentTarget.closest("[dir]")?.getAttribute("dir") ?? document.documentElement.dir) === "rtl";
    let next: number | null = null;
    if (e.key === "ArrowRight" || e.key === "ArrowDown") next = enabled[(pos + (rtl && e.key === "ArrowRight" ? -1 : 1) + enabled.length) % enabled.length];
    else if (e.key === "ArrowLeft" || e.key === "ArrowUp") next = enabled[(pos + (rtl && e.key === "ArrowLeft" ? 1 : -1) + enabled.length) % enabled.length];
    else if (e.key === "Home") next = enabled[0];
    else if (e.key === "End") next = enabled[enabled.length - 1];
    if (next == null) return;
    e.preventDefault();
    refs.current[next]?.focus();
    if (options[next].value !== value) onChange(options[next].value);
  };

  return (
    <div className="segmented sp-seg" role="radiogroup" aria-label={ariaLabel} aria-labelledby={ariaLabelledby}
      data-testid={testId}>
      {options.map((o, i) => {
        const on = o.value === value;
        return (
          <button
            key={String(o.value)}
            ref={(el) => { refs.current[i] = el; }}
            type="button"
            role="radio"
            aria-checked={on}
            disabled={o.disabled}
            title={o.title}
            tabIndex={i === tabStop ? 0 : -1}
            className={on ? "active" : undefined}
            onClick={() => onChange(o.value)}
            onKeyDown={(e) => move(e, i)}
          >
            {on ? <CheckIcon size={14} className="sp-seg__tick" /> : null}
            {o.label}
          </button>
        );
      })}
    </div>
  );
}
