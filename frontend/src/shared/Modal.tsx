import { useId, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { useTranslation } from "react-i18next";

import { CloseIcon } from "./icons";
import { useDialog } from "./useDialog";

/** Centered modal dialog (design V3 accessibility): named by its title, focus kept inside, Escape and the backdrop
 *  close it, focus returns to the opener, and the page behind is inert while it is open. Rendered on <body>. */
export function Modal({
  open,
  onClose,
  title,
  children,
  footer,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  if (!open) return null;
  return (
    <ModalDialog onClose={onClose} title={title} footer={footer}>
      {children}
    </ModalDialog>
  );
}

function ModalDialog({ onClose, title, children, footer }: {
  onClose: () => void;
  title: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  const { t } = useTranslation();
  const ref = useRef<HTMLDivElement>(null);
  const titleId = useId();
  useDialog(ref, { onClose });
  return createPortal(
    <div className="modal-overlay" onMouseDown={onClose}>
      <div ref={ref} className="modal" role="dialog" aria-modal="true" aria-labelledby={titleId}
        onMouseDown={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h2 id={titleId}>{title}</h2>
          <button type="button" className="modal-close" onClick={onClose} aria-label={t("dialog.close")}>
            <CloseIcon />
          </button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>,
    document.body,
  );
}
