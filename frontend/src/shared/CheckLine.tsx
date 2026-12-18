import { useId, type ReactNode } from "react";

/** A checkbox or radio with its label tied by id (the project's label rule), on its own line. */
export function CheckLine({ checked, onChange, children, type = "checkbox", name, value }: {
  checked: boolean; onChange: (checked: boolean) => void; children: ReactNode; type?: "checkbox" | "radio"; name?: string; value?: string;
}) {
  const id = useId();
  return (
    <div className="check-line">
      <input id={id} type={type} name={name} value={value} checked={checked} onChange={(e) => onChange(e.target.checked)} />{" "}
      <label htmlFor={id}>{children}</label>
    </div>
  );
}
