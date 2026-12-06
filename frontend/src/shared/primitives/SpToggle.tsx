import { useId } from "react";

/** An on/off setting (design V3): a real switch with its state written next to it ("On" / "Off"), never a bare
 *  checkbox and never colour alone. `role="switch"` + `aria-checked`; Space and Enter flip it (native button). */
export function SpToggle({
  checked,
  onChange,
  label,
  onText,
  offText,
  disabled = false,
  id,
}: {
  checked: boolean;
  onChange: (next: boolean) => void;
  /** The setting's name, read by assistive tech (it may also be shown elsewhere on the page). */
  label: string;
  onText: string;
  offText: string;
  disabled?: boolean;
  id?: string;
}) {
  const auto = useId();
  const stateId = `${id ?? auto}-state`;
  return (
    <span className="sp-toggle">
      <button
        id={id}
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={label}
        aria-describedby={stateId}
        disabled={disabled}
        className={`sp-toggle__track${checked ? " is-on" : ""}`}
        onClick={() => onChange(!checked)}
      >
        <span className="sp-toggle__thumb" aria-hidden="true" />
      </button>
      <span id={stateId} className="sp-toggle__state" aria-hidden="true">
        {checked ? onText : offText}
      </span>
    </span>
  );
}
