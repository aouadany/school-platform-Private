import type { HTMLAttributes, ReactNode } from "react";

interface SpCardProps extends HTMLAttributes<HTMLDivElement> {
  /** Apply the signature hard offset shadow — 1–2 hero elements per screen only (design-system §3). */
  hero?: boolean;
  /** A card inside a card (design V3: two levels at most; a nested card is a flat, subtle panel, no shadow). */
  nested?: boolean;
  children: ReactNode;
}

/** Brand card (design V3): surface, 12px radius, soft shadow. At most two levels: use `nested` for the inner one. */
export function SpCard({ hero = false, nested = false, className, children, ...rest }: SpCardProps) {
  const classes = `sp-card${hero ? " sp-card--hero" : ""}${nested ? " sp-card--nested" : ""}${className ? ` ${className}` : ""}`;
  return (
    <div className={classes} {...rest}>
      {children}
    </div>
  );
}
