import { useId, useState, type InputHTMLAttributes } from "react";
import { useTranslation } from "react-i18next";

import { SpInput } from "./primitives";

/** A password input with a show/hide button, opt-in per field. Source idea: learnstick e820849e
 *  frontend/src/shared/PasswordField.tsx (rewritten: a text button, no emoji, state written in words). */
export function PasswordField({ label, ...rest }: { label: string } & Omit<InputHTMLAttributes<HTMLInputElement>, "type">) {
  const { t } = useTranslation();
  const [shown, setShown] = useState(false);
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
        <SpInput id={id} type={shown ? "text" : "password"} style={{ flex: 1 }} {...rest} />
        <button type="button" className="sp-btn sp-btn--tertiary" aria-pressed={shown} onClick={() => setShown(!shown)}>
          {shown ? t("auth.hidePassword") : t("auth.showPassword")}
        </button>
      </div>
    </div>
  );
}
