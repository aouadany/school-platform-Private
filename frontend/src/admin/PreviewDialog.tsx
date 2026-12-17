import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import type { PreviewLink } from "../shared/api";
import { Modal } from "../shared/Modal";
import { SpButton, SpSelect } from "../shared/primitives";
import { contentErrorKey } from "./importErrors";

/** A lesson preview (group 5c), or a TRACKED test launch (group 6a, `tracked`). `load` asks the api for a ONE-TIME link to the content server (another origin); the
 *  lesson runs in a sandboxed frame there, never on the app's origin, so it cannot reach the app, its cookies or its data.
 *  Nothing is recorded in a preview. A course with several activities offers a choice; each choice asks for a new link.
 *  A tracked test records everything (marked test); when the lesson exits, it opens the content server's "done" page,
 *  which tells this dialog (a message from the content origin only) and the dialog closes itself. */
export function PreviewDialog({ title, load, onClose, tracked = false, student = false }: {
  /** The course title; null = closed. */
  title: string | null;
  load: (position?: number) => Promise<PreviewLink>;
  onClose: () => void;
  tracked?: boolean;
  /** Group 6b: a student's real launch (counted): their own words, no version, no "test". */
  student?: boolean;
}) {
  const mode = student ? "myCourses.dialog" : tracked ? "testLaunch" : "preview";
  const { t } = useTranslation();
  const [link, setLink] = useState<PreviewLink | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function open(position?: number) {
    setError(null);
    setLink(null);
    try {
      setLink(await load(position));
    } catch (e) {
      const key = contentErrorKey(e);
      setError(!student ? key : key === "testLaunch.error.unavailable" ? "myCourses.error.unavailable"
        : key === "content.course.error.notFound" ? "myCourses.error.notOpen" : key);
    }
  }

  useEffect(() => {
    if (!link) return;
    const origin = new URL(link.url).origin;
    const done = (e: MessageEvent) => {
      if (e.origin === origin && (e.data as { type?: string } | null)?.type === "sp-lesson-done") onClose();
    };
    window.addEventListener("message", done);
    return () => window.removeEventListener("message", done);
  }, [link, onClose]);

  useEffect(() => {
    if (title !== null) void open();
    else {
      setLink(null);
      setError(null);
    }
    // Only when another course is chosen (or the dialog closes): `open` is not a dependency on purpose.
  }, [title]);

  return (
    <Modal open={title !== null} onClose={onClose} wide title={t(student ? "myCourses.dialog.title" : tracked ? "testLaunch.title" : "preview.title", { title: title ?? "" })}
      footer={<SpButton variant="secondary" onClick={onClose}>{t("dialog.close")}</SpButton>}>
      <p style={{ marginBlock: "0 8px" }}>
        <strong>{t(student ? "myCourses.dialog.saved" : tracked ? "testLaunch.recorded" : "preview.notRecorded")}</strong>
        {link && !student && <> {t("preview.version", { number: link.version_number })}</>}
      </p>
      {link && link.aus.length > 1 && (
        <div className="field" style={{ marginBlockEnd: 8 }}>
          <label htmlFor="preview-au">{t("preview.activity")}</label>
          <SpSelect id="preview-au" value={String(link.position)} onChange={(e) => void open(Number(e.target.value))}>
            {link.aus.map((a) => (
              <option key={a.position} value={a.position}>{a.title}</option>
            ))}
          </SpSelect>
        </div>
      )}
      {error && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(error)}</p>}
      {!error && !link && <p role="status">{t("common.loading")}</p>}
      {link && (
        <iframe
          key={link.url}
          src={link.url}
          title={t("preview.frame", { title: link.au_title })}
          sandbox="allow-scripts allow-same-origin"
          referrerPolicy="no-referrer"
          allow="autoplay; fullscreen"
          style={{ flex: 1, inlineSize: "100%", minBlockSize: 360, border: "1px solid var(--sp-border)", borderRadius: 8, background: "#fff" }}
        />
      )}
      <p style={{ marginBlock: "8px 0" }}><small>{t(`${mode}.help`)}</small></p>
    </Modal>
  );
}
