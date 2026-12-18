import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { api, type TeachingItem, type TeachingOpen, type TeachingPage } from "../shared/api";
import { Modal } from "../shared/Modal";
import { SpButton } from "../shared/primitives";
import { PageView } from "./PageView";
import { teachingErrorKey } from "./teachingErrors";

export interface Opening {
  item: TeachingItem;
}

/** Group 7a: opens an item for a look (staff: nothing is recorded).
 *  - page: shown here with our own renderer (no HTML);
 *  - file: a PDF, picture, sound, video or text in a sandboxed frame from the content server (another origin, one-time
 *    link); an office file is a download from there;
 *  - link: the address is shown first, then opens in a new tab without the app as referrer;
 *  - lesson from Our content: like the lesson preview, in a sandboxed frame. */
export function OpenItem({ schoolId, courseId, opening, onClose }: {
  schoolId: string; courseId: string; opening: Opening | null; onClose: () => void;
}) {
  const { t } = useTranslation();
  const item = opening?.item ?? null;
  const [page, setPage] = useState<TeachingPage | null>(null);
  const [link, setLink] = useState<TeachingOpen | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setPage(null);
    setLink(null);
    setError(null);
    if (!item) return;
    let live = true;
    const fail = (e: unknown) => live && setError(teachingErrorKey(e));
    if (item.kind === "page") api.teaching.page(schoolId, courseId, item.id).then((p) => live && setPage(p)).catch(fail);
    else if (item.kind === "file" || item.kind === "lesson") {
      api.teaching.open(schoolId, courseId, item.id).then((l) => live && setLink(l)).catch(fail);
    }
    return () => {
      live = false;
    };
  }, [item, schoolId, courseId]);

  useEffect(() => {
    if (!link || link.opens !== "lesson") return;
    const origin = new URL(link.url).origin;
    const done = (e: MessageEvent) => {
      if (e.origin === origin && (e.data as { type?: string } | null)?.type === "sp-lesson-done") onClose();
    };
    window.addEventListener("message", done);
    return () => window.removeEventListener("message", done);
  }, [link, onClose]);

  const framed = link && (link.opens === "viewer" || link.opens === "lesson");
  return (
    <Modal open={item !== null} onClose={onClose} wide={item?.kind !== "link"} title={item?.title ?? ""}
      footer={<SpButton variant="secondary" onClick={onClose}>{t("dialog.close")}</SpButton>}>
      <p style={{ marginBlock: "0 8px" }}><strong>{t("teaching.open.notRecorded")}</strong></p>
      {error && <p role="alert" className="error-text">{t(error)}</p>}
      {!error && item && item.kind !== "link" && !page && !link && <p role="status">{t("common.loading")}</p>}
      {page && <PageView doc={page.doc} language={page.language} mediaBase={page.media_base} images={page.images} />}
      {item?.kind === "link" && item.url && (
        <>
          <p>{t("teaching.open.linkLeaves")}</p>
          <p style={{ overflowWrap: "anywhere" }}><bdi dir="ltr">{item.url}</bdi></p>
          <p><a href={item.url} target="_blank" rel="noopener noreferrer">{t("teaching.open.openLink")}</a></p>
        </>
      )}
      {link && link.opens === "download" && item?.file && (
        <>
          <p>{t("teaching.open.downloadHelp")}</p>
          <p><a href={link.url} rel="noopener noreferrer">{t("teaching.open.download", { name: item.file.name })}</a></p>
        </>
      )}
      {framed && (
        <iframe key={link.url} src={link.url} title={t("teaching.open.frame", { title: item?.title ?? "" })}
          sandbox="allow-scripts allow-same-origin" referrerPolicy="no-referrer" allow="autoplay; fullscreen"
          style={{ flex: 1, inlineSize: "100%", minBlockSize: 420, border: "1px solid var(--sp-border)", borderRadius: 8, background: "#fff" }} />
      )}
    </Modal>
  );
}
