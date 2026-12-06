import type { ReactNode } from "react";

export type SpBadgeTone = "neutral" | "info" | "success" | "warning" | "danger" | "prior" | "unit";

/** A read-only status badge (design V3): the only fully round (999px) shape in the app, and never clickable, so
 *  a round thing always means "status", never "button". It is a plain <span>: no onClick, no tabIndex. Its words
 *  carry the meaning; the tone only reinforces them. Codes and numbers inside it go in <bdi> (caller). */
export function SpBadge({ tone = "neutral", children, title }: { tone?: SpBadgeTone; children: ReactNode; title?: string }) {
  return (
    <span className={`sp-badge sp-badge--${tone}`} title={title}>
      {children}
    </span>
  );
}
