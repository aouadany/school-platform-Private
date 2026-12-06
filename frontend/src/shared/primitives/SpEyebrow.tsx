import type { ReactNode } from "react";

interface SpEyebrowProps {
  /** Show the signature 7px pulsing dot before the label. */
  dot?: boolean;
  children: ReactNode;
}

/**
 * Brand eyebrow label (design-system §1): JetBrains Mono, uppercase, teal, wide tracking.
 * Used above section titles / key panels. The mono font keeps codes Latin/LTR by nature.
 */
export function SpEyebrow({ dot = false, children }: SpEyebrowProps) {
  return (
    <span className="sp-eyebrow">
      {dot ? <span className="sp-eyebrow__dot" aria-hidden="true" /> : null}
      {children}
    </span>
  );
}
