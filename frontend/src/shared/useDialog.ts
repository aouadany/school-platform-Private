import { useEffect, useRef, type RefObject } from "react";

/** Modal dialog behaviour (design V3 accessibility rules), shared by every overlay dialog:
 *  - focus moves into the dialog when it opens ([data-autofocus], else the first control in its body, else the first
 *    control, else the dialog itself) and returns to the control that opened it when it closes;
 *  - Tab / Shift+Tab stay inside the dialog;
 *  - Escape closes it (unless `canClose` is false, e.g. while saving);
 *  - everything outside it is `inert` (no clicks, no focus, hidden from assistive tech) while it is open.
 *  The dialog must be rendered in a portal on <body> (so its own subtree is not made inert). Dialogs stack: only the
 *  top one reacts to keys, and closing it gives the one below its background back as it was. */

const FOCUSABLE =
  'a[href], area[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), ' +
  'textarea:not([disabled]), iframe, summary, [contenteditable="true"], [tabindex]:not([tabindex="-1"])';

export function focusablesIn(root: HTMLElement): HTMLElement[] {
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
    (el) => !el.closest("[inert]") && el.getAttribute("aria-hidden") !== "true",
  );
}

const stack: HTMLElement[] = [];

export function useDialog(
  ref: RefObject<HTMLElement>,
  {
    open = true,
    onClose,
    canClose = true,
    returnFocus,
  }: {
    open?: boolean;
    onClose: () => void;
    canClose?: boolean;
    /** Where focus goes on close. Defaults to whatever had focus when the dialog opened; pass the opener when a
     *  click may not have focused it (Safari does not focus a clicked button). */
    returnFocus?: RefObject<HTMLElement>;
  },
): void {
  const closeRef = useRef(onClose);
  const canCloseRef = useRef(canClose);
  closeRef.current = onClose;
  canCloseRef.current = canClose;
  const returnRef = useRef(returnFocus);
  returnRef.current = returnFocus;

  useEffect(() => {
    const el = ref.current;
    if (!open || !el) return;
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    stack.push(el);

    // Block the background: every top-level node on <body> that does not hold this dialog.
    const madeInert: Element[] = [];
    for (const node of Array.from(document.body.children)) {
      if (node.contains(el) || node.hasAttribute("inert")) continue;
      node.setAttribute("inert", "");
      madeInert.push(node);
    }

    const body = el.querySelector<HTMLElement>(".modal-body");
    const target =
      el.querySelector<HTMLElement>("[data-autofocus]") ??
      (body ? focusablesIn(body)[0] : undefined) ??
      focusablesIn(el)[0] ??
      el;
    if (target === el && !el.hasAttribute("tabindex")) el.setAttribute("tabindex", "-1");
    target.focus();

    const onKey = (e: KeyboardEvent) => {
      if (stack[stack.length - 1] !== el) return;
      if (e.key === "Escape") {
        if (!canCloseRef.current) return;
        e.preventDefault();
        e.stopPropagation();
        closeRef.current();
        return;
      }
      if (e.key !== "Tab") return;
      const items = focusablesIn(el);
      if (!items.length) {
        e.preventDefault();
        el.focus();
        return;
      }
      const first = items[0];
      const last = items[items.length - 1];
      const active = document.activeElement;
      if (e.shiftKey && (active === first || !el.contains(active))) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && (active === last || !el.contains(active))) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKey);

    return () => {
      document.removeEventListener("keydown", onKey);
      const i = stack.lastIndexOf(el);
      if (i >= 0) stack.splice(i, 1);
      madeInert.forEach((node) => node.removeAttribute("inert"));
      const back = returnRef.current?.current ?? opener;
      if (back && back.isConnected) back.focus();
    };
  }, [open, ref]);
}
