import type { ReactNode } from "react";

type SpChipTone = "info" | "pending" | "success" | "danger";

interface SpChipProps {
  /** Tinted-pill hue (design-system §3): info=teal, pending=orange, success=green, danger=red. */
  tone?: SpChipTone;
  children: ReactNode;
}

/**
 * Brand status chip (design-system §3). Note: content that is an objective code / number
 * (e.g. GE-1.1) should be wrapped by the caller in <Ltr> so it stays an LTR island in RTL text.
 */
export function SpChip({ tone = "info", children }: SpChipProps) {
  return <span className={`sp-chip sp-chip--${tone}`}>{children}</span>;
}
