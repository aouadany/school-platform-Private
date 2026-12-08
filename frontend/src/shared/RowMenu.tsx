import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";

import { SpButton } from "./primitives";

export interface RowMenuItem {
  key: string;
  label: string;
  /** Accessible name when the visible label is not enough (for example it must name the person). */
  ariaLabel?: string;
  onSelect: () => void;
}

/** A small "More" disclosure menu for a table row. Keyboard: Enter/Space/ArrowDown on the button opens it and focuses the
 *  first item; ArrowUp/ArrowDown/Home/End move; Enter/Space chooses; Escape closes and returns focus to the button;
 *  Tab or a click elsewhere closes it. The list opens in the flow of the row (no floating layer to clip or trap). */
export function RowMenu({ label, ariaLabel, items }: { label: string; ariaLabel?: string; items: RowMenuItem[] }) {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const listId = useId();

  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => {
      if (wrap.current && !wrap.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", away);
    return () => document.removeEventListener("mousedown", away);
  }, [open]);

  const focusItem = (i: number) => {
    const els = wrap.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]');
    if (!els || els.length === 0) return;
    els[(i + els.length) % els.length].focus();
  };

  useEffect(() => {
    if (open) focusItem(0);
  }, [open]);

  function onMenuKey(e: KeyboardEvent<HTMLDivElement>) {
    const els = Array.from(wrap.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]') ?? []);
    const at = els.indexOf(document.activeElement as HTMLButtonElement);
    if (e.key === "ArrowDown") { e.preventDefault(); focusItem(at + 1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); focusItem(at - 1); }
    else if (e.key === "Home") { e.preventDefault(); focusItem(0); }
    else if (e.key === "End") { e.preventDefault(); focusItem(els.length - 1); }
    else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setOpen(false); trigger.current?.focus(); }
    else if (e.key === "Tab") setOpen(false);
  }

  return (
    <div ref={wrap}>
      <button ref={trigger} type="button" className="sp-btn sp-btn--tertiary" aria-haspopup="menu" aria-expanded={open} aria-controls={open ? listId : undefined}
        aria-label={ariaLabel} onClick={() => setOpen((o) => !o)}
        onKeyDown={(e) => { if (e.key === "ArrowDown" && !open) { e.preventDefault(); setOpen(true); } }}>
        {label} <span aria-hidden="true">▾</span>
      </button>
      {open && (
        <div id={listId} role="menu" aria-label={ariaLabel ?? label} onKeyDown={onMenuKey}
          style={{ display: "flex", flexDirection: "column", alignItems: "flex-start", marginBlockStart: 4 }}>
          {items.map((it) => (
            <SpButton key={it.key} variant="tertiary" role="menuitem" tabIndex={-1} aria-label={it.ariaLabel}
              onClick={() => {
                // The item disappears when the menu closes; put focus on "More" first so a dialog opened by the item
                // returns focus there when it closes (the dialog remembers whatever had focus when it opened).
                trigger.current?.focus();
                setOpen(false);
                it.onSelect();
              }}>
              {it.label}
            </SpButton>
          ))}
        </div>
      )}
    </div>
  );
}
