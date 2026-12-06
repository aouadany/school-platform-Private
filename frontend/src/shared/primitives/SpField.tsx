import { forwardRef, type InputHTMLAttributes, type SelectHTMLAttributes } from "react";

import { ChevronIcon } from "../icons";

/** Text input (design V3): 10px radius, the theme's strong border, a visible focus ring. The existing
 *  `.text-input` class, so a page moved onto it looks the same as its neighbours. */
export const SpInput = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(function SpInput(
  { className, ...rest }, ref,
) {
  return <input ref={ref} className={`text-input${className ? ` ${className}` : ""}`} {...rest} />;
});

/** Select (design V3): native <select> (keyboard and screen readers for free) with an SVG chevron. */
export const SpSelect = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(function SpSelect(
  { className, children, ...rest }, ref,
) {
  return (
    <span className="sp-select">
      <select ref={ref} className={`select-input${className ? ` ${className}` : ""}`} {...rest}>
        {children}
      </select>
      <ChevronIcon size={16} className="sp-select__chev" />
    </span>
  );
});
