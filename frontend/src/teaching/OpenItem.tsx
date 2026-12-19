import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { api, type MyPage, type TeachingItem, type TeachingOpen } from "../shared/api";
import { Modal } from "../shared/Modal";
import { SpButton } from "../shared/primitives";
import { PageView } from "./PageView";
import { teachingErrorKey } from "./teachingErrors";

/** A one-time link (60 s) for a new tab or a download: asked again every 50 s and just after each click, so the link on
 *  screen always works. */
function useFreshLink(load: (() => Promise<TeachingOpen>) | null) {
  const [link, setLink] = useState<TeachingOpen | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    setLink(null);
    setError(null);
    if (!load) return;
    let live = true;
    load().then((l) => live && setLink(l)).catch((e) => live && setError(teachingErrorKey(e)));
    const again = window.setTimeout(() => setTick((n) => n + 1), 50_000);
    return () => {
      live = false;
      window.clearTimeout(again);
    };
  }, [load, tick]);
  return { link, error, renew: () => window.setTimeout(() => setTick((n) => n + 1), 500) };
}

/** What the viewer needs of an item (a builder item or a student's item). */
export type OpenableItem = Pick<TeachingItem, "id" | "kind" | "title" | "file" | "url">;
export interface Opening {
  item: OpenableItem;
}

/** Group 7a: opens an item for a look (staff: nothing is recorded).
 *  - page: shown here with our own renderer (no HTML);
 *  - file: a picture, sound, video or text in a sandboxed frame from the content server (another origin, one-time link),
 *    with a "new tab" link in case it does not show; a PDF opens in a new tab (Chrome shows no PDF in a sandboxed frame,
 *    tester 2026-12-18); an office file is a download from there;
 *  - link: the address is shown first, then opens in a new tab without the app as referrer;
 *  - lesson from Our content: like the lesson preview, in a sandboxed frame. */
export function OpenItem({ schoolId, courseId, opening, onClose }: {
  schoolId: string; courseId: string; opening: Opening | null; onClose: () => void;
}) {
  const loadPage = useCallback((itemId: string) => api.teaching.page(schoolId, courseId, itemId), [schoolId, courseId]);
  const loadOpen = useCallback((itemId: string) => api.teaching.open(schoolId, courseId, itemId), [schoolId, courseId]);
  return <ItemViewer opening={opening} onClose={onClose} loadPage={loadPage} loadOpen={loadOpen} />;
}

/** The viewer itself. ``student``: the student's own course (7b): what they open is recorded by the server, a link
 *  calls ``onLinkOpened`` (the platform never sees the outside page). */
export function ItemViewer({ opening, onClose, loadPage, loadOpen, student = false, onLinkOpened }: {
  opening: Opening | null;
  onClose: () => void;
  loadPage: (itemId: string) => Promise<MyPage>;
  loadOpen: (itemId: string) => Promise<TeachingOpen>;
  student?: boolean;
  onLinkOpened?: () => void;
}) {
  const { t } = useTranslation();
  const item = opening?.item ?? null;
  const [page, setPage] = useState<MyPage | null>(null);
  const [link, setLink] = useState<TeachingOpen | null>(null);
  const [error, setError] = useState<string | null>(null);

  const isPdf = item?.kind === "file" && item.file?.ext === "pdf";
  const opener = useCallback(() => loadOpen(item!.id), [loadOpen, item]);
  // A file: a separate link for a new tab (a PDF always opens there: Chrome shows no PDF in a sandboxed frame) or the download.
  const tab = useFreshLink(item?.kind === "file" ? opener : null);

  useEffect(() => {
    setPage(null);
    setLink(null);
    setError(null);
    if (!item) return;
    let live = true;
    const fail = (e: unknown) => live && setError(teachingErrorKey(e));
    if (item.kind === "page") loadPage(item.id).then((p) => live && setPage(p)).catch(fail);
    else if (item.kind === "lesson" || (item.kind === "file" && item.file?.opens === "viewer" && !isPdf)) {
      opener().then((l) => live && setLink(l)).catch(fail);
    }
    return () => {
      live = false;
    };
  }, [item, isPdf, opener, loadPage]);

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
      {!student && <p style={{ marginBlock: "0 8px" }}><strong>{t("teaching.open.notRecorded")}</strong></p>}
      {(error ?? tab.error) && <p role="alert" className="error-text">{t((error ?? tab.error)!)}</p>}
      {!error && item && (item.kind === "page" || item.kind === "lesson" || (item.kind === "file" && item.file?.opens === "viewer" && !isPdf)) && !page && !link && <p role="status">{t("common.loading")}</p>}
      {page && <PageView doc={page.doc} language={page.language} mediaBase={page.media_base} images={page.images}
        files={page.files} htmlBlocks={page.html_blocks !== false} />}
      {item?.kind === "link" && item.url && (
        <>
          <p>{t("teaching.open.linkLeaves")}</p>
          <p style={{ overflowWrap: "anywhere" }}><bdi dir="ltr">{item.url}</bdi></p>
          <p><a href={item.url} target="_blank" rel="noopener noreferrer" onClick={onLinkOpened}>{t("teaching.open.openLink")}</a></p>
        </>
      )}
      {item?.kind === "file" && item.file && item.file.opens === "download" && (
        <>
          <p>{t("teaching.open.downloadHelp")}</p>
          {tab.link ? <p><a href={tab.link.url} rel="noopener noreferrer" onClick={tab.renew}>{t("teaching.open.download", { name: item.file.name })}</a></p>
            : !tab.error && <p role="status">{t("common.loading")}</p>}
        </>
      )}
      {isPdf && item?.file && (
        <>
          <p>{t("teaching.open.pdfHelp")}</p>
          {tab.link ? <p><a href={tab.link.url} target="_blank" rel="noopener noreferrer" onClick={tab.renew}>{t("teaching.open.pdf", { name: item.file.name })}</a></p>
            : !tab.error && <p role="status">{t("common.loading")}</p>}
        </>
      )}
      {framed && (
        <iframe key={link.url} src={link.url} title={t("teaching.open.frame", { title: item?.title ?? "" })}
          sandbox="allow-scripts allow-same-origin" referrerPolicy="no-referrer" allow="autoplay; fullscreen"
          style={{ flex: 1, inlineSize: "100%", minBlockSize: 420, border: "1px solid var(--sp-border)", borderRadius: 8, background: "#fff" }} />
      )}
      {framed && item?.kind === "file" && tab.link && (
        <p style={{ marginBlock: "8px 0" }}>
          {t("teaching.open.notShowing")}{" "}
          <a href={tab.link.url} target="_blank" rel="noopener noreferrer" onClick={tab.renew}>{t("teaching.open.newTab")}</a>
        </p>
      )}
    </Modal>
  );
}
