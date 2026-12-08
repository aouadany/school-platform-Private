import { useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { Modal } from "../shared/Modal";
import { SpButton, SpInput } from "../shared/primitives";
import { classErrorKey } from "./classErrors";

const MIN_TEMP_PASSWORD = 10; // the server enforces the same floor

interface Person {
  id: string;
  display_name: string;
}

/** The reset-password dialog for a student of a class (teacher, coordinator or school admin): generate a temporary
 *  password (shown once) or type one. The same words and the same two steps as the People page. */
export function ResetStudentPassword({ person, onClose, reset }: {
  person: Person | null;
  onClose: () => void;
  reset: (id: string, newPassword?: string) => Promise<{ temporary_password: string }>;
}) {
  const { t } = useTranslation();
  const [mode, setMode] = useState<"generate" | "type">("generate");
  const [typed, setTyped] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [reveal, setReveal] = useState<{ who: string; password: string | null } | null>(null);

  useEffect(() => {
    if (person) {
      setMode("generate");
      setTyped("");
      setError(null);
    }
  }, [person]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!person) return;
    if (mode === "type" && typed.trim().length < MIN_TEMP_PASSWORD) {
      setError("admin.users.resetDialog.tooShort");
      return;
    }
    setError(null);
    try {
      const r = await reset(person.id, mode === "type" ? typed.trim() : undefined);
      setReveal({ who: person.display_name, password: mode === "type" ? null : r.temporary_password });
      onClose();
    } catch (err) {
      setError(classErrorKey(err));
    }
  }

  return (
    <>
      <Modal
        open={person !== null}
        onClose={onClose}
        title={t("admin.users.resetDialog.title", { name: person?.display_name })}
        footer={<SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>}
      >
        <form onSubmit={submit}>
          <p>{t("admin.users.resetDialog.body")}</p>
          <fieldset style={{ border: 0, padding: 0, margin: 0 }}>
            <legend style={{ position: "absolute", inlineSize: 1, blockSize: 1, overflow: "hidden", clip: "rect(0 0 0 0)" }}>
              {t("admin.users.resetDialog.choice")}
            </legend>
            <label htmlFor="cls-reset-generate" style={{ display: "block", marginBlock: 8 }}>
              <input id="cls-reset-generate" type="radio" name="cls-reset-mode" checked={mode === "generate"} onChange={() => setMode("generate")} />{" "}
              {t("admin.users.resetDialog.generate")}
            </label>
            <label htmlFor="cls-reset-type" style={{ display: "block", marginBlock: 8 }}>
              <input id="cls-reset-type" type="radio" name="cls-reset-mode" checked={mode === "type"} onChange={() => setMode("type")} />{" "}
              {t("admin.users.resetDialog.type")}
            </label>
          </fieldset>
          {mode === "type" && (
            <div className="field">
              <label htmlFor="cls-reset-typed">{t("admin.users.resetDialog.typedLabel")}</label>
              <SpInput id="cls-reset-typed" dir="ltr" autoComplete="off" value={typed} onChange={(e) => setTyped(e.target.value)} />
              <small>{t("admin.users.resetDialog.typedHint", { count: MIN_TEMP_PASSWORD })}</small>
            </div>
          )}
          {error && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(error, { count: MIN_TEMP_PASSWORD })}</p>}
          <SpButton type="submit">{t("admin.users.resetDialog.submit")}</SpButton>
        </form>
      </Modal>
      <Modal
        open={reveal !== null}
        onClose={() => setReveal(null)}
        title={t("admin.users.revealTitle")}
        footer={<SpButton onClick={() => setReveal(null)}>{t("dialog.close")}</SpButton>}
      >
        {reveal?.password === null ? (
          <p>{t("admin.users.resetDialog.typedDone", { name: reveal?.who })}</p>
        ) : (
          <>
            <p>{t("admin.users.revealBody", { name: reveal?.who })}</p>
            <p><code dir="ltr" data-testid="temp-password" style={{ fontSize: "1.2em" }}>{reveal?.password}</code></p>
          </>
        )}
        <p>{t("admin.users.revealNote")}</p>
      </Modal>
    </>
  );
}
