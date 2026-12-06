import type { ButtonHTMLAttributes, ReactNode } from "react";

type SpButtonVariant = "primary" | "secondary" | "tertiary";

interface SpButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: SpButtonVariant;
  children: ReactNode;
}

/**
 * Button (design V3): 10px radius; "primary" is the solid navy (Slate: sky) action, ONE per context (a form, a
 * card, a dialog); the rest are "secondary" (outlined) or "tertiary" (text). Same look as the legacy `.btn`
 * classes. Forwards all native button props; `className` is appended, not overridden.
 */
export function SpButton({ variant = "primary", className, children, type, ...rest }: SpButtonProps) {
  const classes = `sp-btn sp-btn--${variant}${className ? ` ${className}` : ""}`;
  return (
    <button type={type ?? "button"} className={classes} {...rest}>
      {children}
    </button>
  );
}
