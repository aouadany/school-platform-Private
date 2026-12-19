import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { CheckLine } from "../shared/CheckLine";
import { Modal } from "../shared/Modal";
import { SpButton, SpInput, SpSelect } from "../shared/primitives";
import { parseVideo } from "./docNodes";
import { latexProblem, MathView, PALETTE, plain } from "./maths";
import { teachingErrorKey } from "./teachingErrors";

/** Group 8a: the dialogs of the document editor's new elements. Every field has a visible label; errors are said in
 *  words next to the field; the dialogs keep the focus (shared Modal). */

// --- Maths -----------------------------------------------------------------------------------------------------------------

interface MathFieldLike extends HTMLElement {
  value: string;
  executeCommand: (cmd: unknown) => boolean;
}

/** MathLive's maths keyboard is a web component; it is loaded only when the dialog opens (and never in tests, where
 *  the LaTeX field does the same job). */
async function makeMathField(): Promise<MathFieldLike | null> {
  if (typeof navigator !== "undefined" && /jsdom/i.test(navigator.userAgent)) return null;
  const { MathfieldElement } = await import("mathlive");
  const M = MathfieldElement as unknown as { fontsDirectory: string | null; soundsDirectory: string | null };
  M.fontsDirectory = "/mathlive-fonts";
  M.soundsDirectory = null;
  return new MathfieldElement() as unknown as MathFieldLike;
}

export function MathDialog({ open, initial, onClose, onSave }: {
  open: boolean;
  initial: { latex: string; block: boolean } | null;
  onClose: () => void;
  onSave: (latex: string, block: boolean) => void;
}) {
  const { t } = useTranslation();
  const [latex, setLatex] = useState("");
  const [block, setBlock] = useState(false);
  const [error, setError] = useState<{ key: string; command?: string } | null>(null);
  const holder = useRef<HTMLDivElement>(null);
  const field = useRef<MathFieldLike | null>(null);

  useEffect(() => {
    if (!open) return;
    setLatex(initial?.latex ?? "");
    setBlock(initial?.block ?? false);
    setError(null);
    let live = true;
    makeMathField().then((mf) => {
      if (!live || !mf || !holder.current) return;
      mf.value = initial?.latex ?? "";
      mf.setAttribute("aria-label", t("doc.math.field"));
      mf.addEventListener("input", () => {
        setLatex(mf.value);
        setError(null);
      });
      holder.current.replaceChildren(mf);
      field.current = mf;
      mf.focus();
    }).catch(() => undefined);
    return () => {
      live = false;
      field.current?.remove();
      field.current = null;
    };
  }, [open, initial, t]);

  function insert(snippet: string) {
    const mf = field.current;
    if (mf) {
      mf.executeCommand(["insert", snippet]);
      mf.focus();
      setLatex(mf.value);
    } else {
      setLatex((v) => (v ? `${v} ` : "") + plain(snippet));
    }
    setError(null);
  }

  function typed(v: string) {
    setLatex(v);
    setError(null);
    if (field.current) field.current.value = v;
  }

  function save() {
    const problem = latexProblem(latex);
    if (problem) return setError(problem);
    onSave(latex.trim(), block);
  }

  return (
    <Modal open={open} onClose={onClose} wide title={t(initial ? "doc.math.editTitle" : "doc.math.title")}
      footer={<>
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton onClick={save}>{t(initial ? "doc.apply" : "doc.math.insert")}</SpButton>
      </>}>
      <p>{t("doc.math.help")}</p>
      <div ref={holder} className="doc-mathfield" />
      <div role="group" aria-label={t("doc.math.palette")} className="doc-palette">
        {PALETTE.map((p) => (
          <button key={p.key} type="button" className="tool-btn" aria-label={t(`doc.math.p.${p.key}`)} title={t(`doc.math.p.${p.key}`)}
            onMouseDown={(e) => e.preventDefault()} onClick={() => insert(p.latex)}>
            <span aria-hidden="true">{p.label}</span>
          </button>
        ))}
      </div>
      <div className="field">
        <label htmlFor="math-latex">{t("doc.math.latex")}</label>
        <textarea id="math-latex" className="text-input" dir="ltr" rows={2} maxLength={2000} value={latex}
          aria-describedby="math-latex-help" aria-invalid={Boolean(error)} onChange={(e) => typed(e.target.value)}
          style={{ fontFamily: "monospace" }} />
        <small id="math-latex-help">{t("doc.math.latexHelp")}</small>
        {error && <p role="alert" className="error-text">{t(error.key, { command: `\\${error.command ?? ""}` })}</p>}
      </div>
      <CheckLine checked={block} onChange={setBlock}>{t("doc.math.ownLine")}</CheckLine>
      {latex.trim() && !latexProblem(latex) && (
        <div className="field">
          <strong>{t("doc.math.preview")}</strong>
          <div className="doc-math-preview"><MathView latex={latex.trim()} display={block ? "block" : "inline"} /></div>
        </div>
      )}
    </Modal>
  );
}

// --- Video ----------------------------------------------------------------------------------------------------------------

export function VideoDialog({ open, initial, onClose, onSave }: {
  open: boolean;
  initial: { provider: string; videoId: string; title: string } | null;
  onClose: () => void;
  onSave: (attrs: { provider: string; videoId: string; title: string }) => void;
}) {
  const { t } = useTranslation();
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!open) return;
    setUrl(initial ? (initial.provider === "youtube" ? `https://www.youtube.com/watch?v=${initial.videoId}` : `https://vimeo.com/${initial.videoId}`) : "");
    setTitle(initial?.title ?? "");
    setError(null);
  }, [open, initial]);
  function save() {
    const v = parseVideo(url);
    if (!v) return setError("doc.video.badLink");
    if (!title.trim()) return setError("doc.video.needTitle");
    onSave({ ...v, title: title.trim() });
  }
  return (
    <Modal open={open} onClose={onClose} title={t(initial ? "doc.video.editTitle" : "doc.video.title")}
      footer={<>
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton onClick={save}>{t(initial ? "doc.apply" : "doc.video.insert")}</SpButton>
      </>}>
      <div className="field">
        <label htmlFor="video-url">{t("doc.video.link")}</label>
        <SpInput id="video-url" dir="ltr" inputMode="url" value={url} aria-describedby="video-help"
          onChange={(e) => (setUrl(e.target.value), setError(null))} />
        <small id="video-help">{t("doc.video.help")}</small>
      </div>
      <div className="field">
        <label htmlFor="video-title">{t("doc.video.name")}</label>
        <SpInput id="video-title" maxLength={200} value={title} aria-describedby="video-title-help"
          onChange={(e) => (setTitle(e.target.value), setError(null))} />
        <small id="video-title-help">{t("doc.video.nameHelp")}</small>
      </div>
      <p>{t("doc.video.privacy")}</p>
      {error && <p role="alert" className="error-text">{t(error)}</p>}
    </Modal>
  );
}

// --- Attached file -----------------------------------------------------------------------------------------------------------

export const ATTACH_ACCEPT = ".pdf,.png,.jpg,.jpeg,.gif,.webp,.mp3,.m4a,.ogg,.wav,.mp4,.webm,.txt,.docx,.pptx,.xlsx,.odt,.odp,.ods";

export function FileDialog({ open, onClose, upload }: { open: boolean; onClose: () => void; upload: (f: File) => Promise<void> }) {
  const { t } = useTranslation();
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (open) {
      setFile(null);
      setError(null);
    }
  }, [open]);
  async function go() {
    if (!file) return setError("doc.file.choose");
    setBusy(true);
    try {
      await upload(file);
      onClose();
    } catch (e) {
      setError(teachingErrorKey(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal open={open} onClose={onClose} title={t("doc.file.title")}
      footer={<>
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton onClick={() => void go()} disabled={busy}>{busy ? t("common.saving") : t("doc.file.insert")}</SpButton>
      </>}>
      <div className="field">
        <label htmlFor="doc-file">{t("doc.file.label")}</label>
        <input id="doc-file" type="file" accept={ATTACH_ACCEPT} aria-describedby="doc-file-help"
          onChange={(e) => (setFile(e.target.files?.[0] ?? null), setError(null))} />
        <small id="doc-file-help">{t("doc.file.help")}</small>
      </div>
      {error && <p role="alert" className="error-text">{t(error)}</p>}
    </Modal>
  );
}

// --- Box ------------------------------------------------------------------------------------------------------------------

export function BoxDialog({ open, current, onClose, onSave, onRemove }: {
  open: boolean;
  current: string | null;
  onClose: () => void;
  onSave: (tone: string) => void;
  onRemove: () => void;
}) {
  const { t } = useTranslation();
  const [tone, setTone] = useState("note");
  useEffect(() => {
    if (open) setTone(current ?? "note");
  }, [open, current]);
  return (
    <Modal open={open} onClose={onClose} title={t("doc.box.title")}
      footer={<>
        {current && <SpButton variant="secondary" onClick={onRemove}>{t("doc.box.remove")}</SpButton>}
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton onClick={() => onSave(tone)}>{t(current ? "doc.apply" : "doc.box.insert")}</SpButton>
      </>}>
      <p>{t("doc.box.help")}</p>
      <div className="field">
        <label htmlFor="box-tone">{t("doc.box.kind")}</label>
        <SpSelect id="box-tone" value={tone} onChange={(e) => setTone(e.target.value)}>
          <option value="note">{t("doc.box.note")}</option>
          <option value="tip">{t("doc.box.tip")}</option>
          <option value="warning">{t("doc.box.warning")}</option>
        </SpSelect>
      </div>
    </Modal>
  );
}

// --- HTML block -------------------------------------------------------------------------------------------------------------

export function HtmlDialog({ open, initial, onClose, onSave }: {
  open: boolean;
  initial: { html: string; title: string; height: number } | null;
  onClose: () => void;
  onSave: (attrs: { html: string; title: string; height: number }) => void;
}) {
  const { t } = useTranslation();
  const [html, setHtml] = useState("");
  const [title, setTitle] = useState("");
  const [height, setHeight] = useState("400");
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!open) return;
    setHtml(initial?.html ?? "");
    setTitle(initial?.title ?? "");
    setHeight(String(initial?.height ?? 400));
    setError(null);
  }, [open, initial]);
  function save() {
    const h = Number(height);
    if (!html.trim() || html.length > 50_000) return setError("doc.html.needCode");
    if (!title.trim()) return setError("doc.html.needTitle");
    if (!Number.isInteger(h) || h < 100 || h > 1200) return setError("doc.html.badHeight");
    onSave({ html, title: title.trim(), height: h });
  }
  return (
    <Modal open={open} onClose={onClose} wide title={t(initial ? "doc.html.editTitle" : "doc.html.title")}
      footer={<>
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton onClick={save}>{t(initial ? "doc.apply" : "doc.html.insert")}</SpButton>
      </>}>
      <p>{t("doc.html.help")}</p>
      <p><strong>{t("doc.html.warning")}</strong></p>
      <div className="field">
        <label htmlFor="html-title">{t("doc.html.name")}</label>
        <SpInput id="html-title" maxLength={200} value={title} aria-describedby="html-title-help"
          onChange={(e) => (setTitle(e.target.value), setError(null))} />
        <small id="html-title-help">{t("doc.html.nameHelp")}</small>
      </div>
      <div className="field">
        <label htmlFor="html-code">{t("doc.html.code")}</label>
        <textarea id="html-code" className="text-input" dir="ltr" rows={8} maxLength={50_000} value={html}
          onChange={(e) => (setHtml(e.target.value), setError(null))} style={{ fontFamily: "monospace" }} />
      </div>
      <div className="field">
        <label htmlFor="html-height">{t("doc.html.height")}</label>
        <SpInput id="html-height" type="number" min={100} max={1200} step={10} value={height}
          onChange={(e) => (setHeight(e.target.value), setError(null))} />
      </div>
      {error && <p role="alert" className="error-text">{t(error)}</p>}
    </Modal>
  );
}
