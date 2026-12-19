import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";
import Image from "@tiptap/extension-image";
import { Table, TableCell, TableHeader, TableRow } from "@tiptap/extension-table";
import { EditorContent, useEditor, useEditorState, type Editor, type JSONContent } from "@tiptap/react";
import { NodeSelection } from "@tiptap/pm/state";
import StarterKit from "@tiptap/starter-kit";

import { useSchool } from "../schools/SchoolContext";
import { api, type PageDoc, type PageFile, type PageLanguage, type TeachingPage } from "../shared/api";
import { Modal } from "../shared/Modal";
import { SpButton, SpInput, SpSelect } from "../shared/primitives";
import { BoxDialog, FileDialog, HtmlDialog, MathDialog, VideoDialog } from "./docDialogs";
import { Attachment, Callout, DOC_ATTRS, HtmlBlock, MathBlock, MathInline, Video, type DocNodeOptions } from "./docNodes";
import { PageView } from "./PageView";
import "./teaching.css";
import { teachingErrorKey } from "./teachingErrors";

/** An image of THIS course: the page stores only its file id and text alternative; the address (content server, 3 hours)
 *  is added for the editor and taken away again before saving. */
const CourseImage = Image.extend({
  addAttributes() {
    return { ...this.parent?.(), fileId: { default: null } };
  },
});

const LINK = /^(https:\/\/\S+|mailto:\S+)$/i;

/** What the server stores: the document without addresses, sizes or link targets (it refuses anything else). */
/** The id the server gives an HTML block (sha256 of its HTML, 32 hex): the preview can show a block once it is saved. */
export async function embedIdOf(html: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(html));
  return Array.from(new Uint8Array(digest)).map((b) => b.toString(16).padStart(2, "0")).join("").slice(0, 32);
}

function embedIds(n: JSONContent, into = new Set<string>()): Set<string> {
  if (n.type === "htmlBlock" && typeof n.attrs?.embedId === "string") into.add(n.attrs.embedId);
  for (const c of n.content ?? []) embedIds(c, into);
  return into;
}

/** ``savedEmbeds`` (preview only): HTML blocks whose page is on the content server keep their id, so they show. */
export function cleanDoc(n: JSONContent, savedEmbeds?: Set<string>): PageDoc {
  const out: PageDoc = { type: n.type ?? "paragraph" };
  if (n.attrs) {
    const keep: Record<string, unknown> = {};
    const allowed: Record<string, string[]> = {
      heading: ["level"], orderedList: ["start", "type"], image: ["fileId", "alt"],
      tableHeader: ["colspan", "rowspan", "colwidth"], tableCell: ["colspan", "rowspan", "colwidth"], ...DOC_ATTRS,
    };
    for (const k of allowed[out.type] ?? []) {
      const v = n.attrs[k];
      if (v !== null && v !== undefined && v !== "") keep[k] = v;
    }
    if (out.type === "orderedList" && keep.start === 1) delete keep.start;
    if (out.type === "htmlBlock" && savedEmbeds?.has(String(n.attrs.embedId))) keep.embedId = n.attrs.embedId;
    if (Object.keys(keep).length) out.attrs = keep;
  }
  if (n.type === "text") {
    out.text = n.text ?? "";
    const marks = (n.marks ?? []).map((m) => (m.type === "link" ? { type: "link", attrs: { href: m.attrs?.href } } : { type: m.type }));
    if (marks.length) out.marks = marks;
  }
  if (n.content) out.content = n.content.map((c) => cleanDoc(c, savedEmbeds));
  return out;
}

/** The stored page with the image addresses the editor needs. */
function withSources(doc: PageDoc, base: string, images: Record<string, string>): JSONContent {
  const walk = (n: PageDoc): JSONContent => {
    const out: JSONContent = { ...n, content: n.content?.map(walk) } as JSONContent;
    if (n.type === "image") {
      const path = images[String(n.attrs?.fileId ?? "")];
      out.attrs = { ...n.attrs, src: path ? base + path : "" };
    }
    if (!n.content) delete out.content;
    return out;
  };
  return walk(doc);
}

type DocDialog =
  | { kind: "math"; pos?: number; initial: { latex: string; block: boolean } | null }
  | { kind: "video"; pos?: number; initial: { provider: string; videoId: string; title: string } | null }
  | { kind: "html"; pos?: number; initial: { html: string; title: string; height: number } | null }
  | { kind: "file" }
  | { kind: "box"; current: string | null };

const OFFICE = new Set(["docx", "pptx", "xlsx", "odt", "odp", "ods"]);

/** Group 7a: the page editor. Structured content only (headings, paragraphs, lists, quotes, links, images, tables), saved
 *  as JSON, never HTML. The page's language sets the writing direction (Arabic: right to left). Every toolbar button has
 *  a visible label and says when it is on; images need a text alternative. */
export function PageEditorPage() {
  const { t } = useTranslation();
  const { id = "", itemId = "" } = useParams();
  const { current } = useSchool();
  const [page, setPage] = useState<TeachingPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [language, setLanguage] = useState<PageLanguage>("en");
  const [images, setImages] = useState<Record<string, string>>({});
  const [status, setStatus] = useState<"saved" | "changed" | "saving">("saved");
  const [preview, setPreview] = useState(false);
  const [linkOpen, setLinkOpen] = useState(false);
  const [imageOpen, setImageOpen] = useState(false);
  // 8a: the attached course files (names for the cards, paths for the preview) and the open element dialog
  const [files, setFiles] = useState<Record<string, PageFile>>({});
  const [dialog, setDialog] = useState<DocDialog | null>(null);
  const [savedEmbeds, setSavedEmbeds] = useState<Set<string>>(new Set());
  const filesRef = useRef(files);
  const editorRef = useRef<Editor | null>(null);
  filesRef.current = files;
  const nodeOptions: DocNodeOptions = {
    onEdit: (name, pos, attrs) => {
      if (name === "math" || name === "mathBlock") {
        setDialog({ kind: "math", pos, initial: { latex: String(attrs.latex ?? ""), block: name === "mathBlock" } });
      } else if (name === "video") {
        setDialog({ kind: "video", pos, initial: { provider: String(attrs.provider), videoId: String(attrs.videoId), title: String(attrs.title ?? "") } });
      } else if (name === "htmlBlock") {
        setDialog({ kind: "html", pos, initial: { html: String(attrs.html ?? ""), title: String(attrs.title ?? ""), height: Number(attrs.height ?? 400) } });
      } else if (name === "callout") {
        editorRef.current?.commands.setTextSelection(pos + 2); // inside the box, so Change / Take out act on THIS box
        setDialog({ kind: "box", current: String(attrs.tone ?? "note") });
      }
    },
    fileName: (fid) => filesRef.current[fid]?.name ?? null,
  };
  const optionsRef = useRef(nodeOptions);
  optionsRef.current = nodeOptions;
  const relay: DocNodeOptions = {
    onEdit: (n, p, a) => optionsRef.current.onEdit(n, p, a),
    fileName: (fid) => optionsRef.current.fileName(fid),
  };

  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        heading: { levels: [2, 3, 4] }, code: false, codeBlock: false,
        link: { openOnClick: false, autolink: false, protocols: ["mailto"], isAllowedUri: (url) => LINK.test(url) },
      }),
      CourseImage.configure({ inline: false, allowBase64: false }),
      Table.configure({ resizable: false }), TableRow, TableHeader, TableCell,
      MathInline.configure(relay), MathBlock.configure(relay), Video.configure(relay), Attachment.configure(relay),
      HtmlBlock.configure(relay), Callout.configure(relay),
    ],
    content: "",
    editable: false,
    immediatelyRender: true,
    onUpdate: () => setStatus("changed"),
  });
  editorRef.current = editor;

  useEffect(() => {
    if (!current) return;
    let live = true;
    api.teaching.page(current.id, id, itemId).then((p) => {
      if (!live) return;
      setPage(p);
      setTitle(p.title);
      setLanguage(p.language);
      setImages(p.images);
      // the cards are drawn as soon as the content is set: they must know the files already (tester 8a item 8)
      filesRef.current = p.files ?? {};
      setFiles(p.files ?? {});
      setSavedEmbeds(embedIds(p.doc as JSONContent));
      editor?.commands.setContent(withSources(p.doc, p.media_base, p.images), { emitUpdate: false });
      editor?.setEditable(p.can_edit);
      setStatus("saved");
    }).catch((e) => live && setError(teachingErrorKey(e)));
    return () => {
      live = false;
    };
  }, [current, id, itemId, editor]);

  async function save() {
    if (!current || !editor || !page) return;
    setStatus("saving");
    setError(null);
    try {
      const json = editor.getJSON();
      await api.teaching.patchItem(current.id, id, itemId, { title: title.trim(), payload: { language, doc: cleanDoc(json) } });
      setSavedEmbeds(embedIds(json));
      setStatus("saved");
    } catch (e) {
      setError(teachingErrorKey(e));
      setStatus("changed");
    }
  }

  const back = <p><Link to={`/courses/${id}`}>{t("teaching.page.back")}</Link></p>;
  if (error && !page) {
    return <main className="teaching-main">{back}<p role="alert" className="error-text">{t(error)}</p></main>;
  }
  const doc = editor ? cleanDoc(editor.getJSON(), savedEmbeds) : null;
  return (
    <main className="teaching-main">
      {back}
      <h1>{page ? t("teaching.page.title", { title: page.title }) : t("common.loading")}</h1>
      {page && page.can_edit && (
        <div className="teaching-row">
          <div className="field">
            <label htmlFor="page-title">{t("teaching.field.title")}</label>
            <SpInput id="page-title" value={title} maxLength={200} onChange={(e) => (setTitle(e.target.value), setStatus("changed"))} />
          </div>
          <div className="field">
            <label htmlFor="page-lang">{t("teaching.field.pageLanguage")}</label>
            <SpSelect id="page-lang" value={language} onChange={(e) => (setLanguage(e.target.value as PageLanguage), setStatus("changed"))}>
              <option value="en">{t("teaching.language.en")}</option>
              <option value="fr">{t("teaching.language.fr")}</option>
              <option value="ar">{t("teaching.language.ar")}</option>
            </SpSelect>
          </div>
        </div>
      )}
      {error && <p role="alert" className="error-text">{t(error)}</p>}
      {page && page.can_edit && editor && (
        <>
          <Toolbar editor={editor} onLink={() => setLinkOpen(true)} onImage={() => setImageOpen(true)}
            htmlAllowed={page.html_blocks !== false} onOpen={(kind) => {
              if (kind === "box") setDialog({ kind, current: editor.isActive("callout") ? String(editor.getAttributes("callout").tone ?? "note") : null });
              else if (kind === "file") setDialog({ kind });
              else setDialog({ kind, initial: null });
            }} />
          <div className="teaching-row" style={{ justifyContent: "space-between" }}>
            <SpButton variant="secondary" aria-pressed={preview} onClick={() => setPreview((v) => !v)}>
              {preview ? t("teaching.page.backToEditing") : t("teaching.page.preview")}
            </SpButton>
            <span role="status">{t(`teaching.page.status.${status}`)}</span>
            <SpButton onClick={() => void save()} disabled={status === "saving" || !title.trim()}>{t("teaching.page.save")}</SpButton>
          </div>
        </>
      )}
      <div hidden={preview && Boolean(page?.can_edit)} className="page-editor" lang={language} dir={language === "ar" ? "rtl" : "ltr"}>
        <EditorContent editor={editor} aria-label={t("teaching.page.contentLabel")} />
      </div>
      {page && ((preview && page.can_edit) || !page.can_edit) && doc && (
        <div className="page-preview">
          <PageView doc={doc} language={language} mediaBase={page.media_base} images={images} files={files}
            htmlBlocks={page.html_blocks !== false} />
        </div>
      )}
      {editor && (
        <LinkDialog open={linkOpen} editor={editor} onClose={() => setLinkOpen(false)} />
      )}
      {editor && page && current && (
        <>
          <MathDialog open={dialog?.kind === "math"} initial={dialog?.kind === "math" ? dialog.initial : null}
            onClose={() => setDialog(null)}
            onSave={(latex, block) => {
              place(editor, dialog, { type: block ? "mathBlock" : "math", attrs: { latex } });
              setDialog(null);
            }} />
          <VideoDialog open={dialog?.kind === "video"} initial={dialog?.kind === "video" ? dialog.initial : null}
            onClose={() => setDialog(null)}
            onSave={(attrs) => {
              place(editor, dialog, { type: "video", attrs });
              setDialog(null);
            }} />
          <HtmlDialog open={dialog?.kind === "html"} initial={dialog?.kind === "html" ? dialog.initial : null}
            onClose={() => setDialog(null)}
            onSave={(attrs) => {
              const at = dialog;
              setDialog(null);
              void embedIdOf(attrs.html).then((embedId) => place(editor, at, { type: "htmlBlock", attrs: { ...attrs, embedId } }));
            }} />
          <BoxDialog open={dialog?.kind === "box"} current={dialog?.kind === "box" ? dialog.current : null}
            onClose={() => setDialog(null)}
            onSave={(tone) => {
              if (editor.isActive("callout")) editor.chain().focus().updateAttributes("callout", { tone }).run();
              else editor.chain().focus().wrapIn("callout", { tone }).run();
              setDialog(null);
            }}
            onRemove={() => {
              editor.chain().focus().lift("callout").run();
              setDialog(null);
            }} />
          <FileDialog open={dialog?.kind === "file"} onClose={() => setDialog(null)}
            upload={async (file) => {
              const up = await api.teaching.upload(current.id, id, file, "file");
              const added: PageFile = { path: up.path, name: up.name, ext: up.ext, size: up.size, opens: OFFICE.has(up.ext) ? "download" : "viewer" };
              // known BEFORE the card is drawn (the card does not redraw when the list changes; tester 8a item 8)
              filesRef.current = { ...filesRef.current, [up.id]: added };
              setFiles(filesRef.current);
              insertHere(editor, { type: "attachment", attrs: { fileId: up.id } });
              setStatus("changed");
            }} />
        </>
      )}
      {editor && page && current && (
        <ImageDialog open={imageOpen} onClose={() => setImageOpen(false)}
          upload={async (file, alt) => {
            const up = await api.teaching.upload(current.id, id, file, "image");
            setImages((m) => ({ ...m, [up.id]: up.path }));
            insertHere(editor, { type: "image", attrs: { src: page.media_base + up.path, alt, fileId: up.id } });
            setStatus("changed");
          }} />
      )}
    </main>
  );
}

/** Puts a new element at the cursor, or (editing) in place of the element at its position. */
function place(editor: Editor, dialog: DocDialog | null, node: JSONContent) {
  const pos = dialog && "pos" in dialog ? dialog.pos : undefined;
  if (typeof pos === "number") editor.chain().focus().setNodeSelection(pos).insertContent(node).run();
  else insertHere(editor, node);
}

/** A new element goes at the cursor; when a whole element is selected (a video, a file card just added), it goes AFTER
 *  it instead of replacing it. */
function insertHere(editor: Editor, node: JSONContent) {
  const sel = editor.state.selection;
  if (sel instanceof NodeSelection) editor.chain().focus().insertContentAt(sel.to, node).run();
  else editor.chain().focus().insertContent(node).run();
}

function Toolbar({ editor, onLink, onImage, onOpen, htmlAllowed }: {
  editor: Editor; onLink: () => void; onImage: () => void; onOpen: (kind: "math" | "video" | "file" | "box" | "html") => void;
  htmlAllowed: boolean;
}) {
  const { t } = useTranslation();
  const s = useEditorState({
    editor,
    selector: ({ editor: e }) => ({
      h2: e.isActive("heading", { level: 2 }), h3: e.isActive("heading", { level: 3 }), bold: e.isActive("bold"),
      italic: e.isActive("italic"), underline: e.isActive("underline"), strike: e.isActive("strike"),
      bullet: e.isActive("bulletList"), ordered: e.isActive("orderedList"), quote: e.isActive("blockquote"),
      link: e.isActive("link"), table: e.isActive("table"), undo: e.can().undo(), redo: e.can().redo(),
      box: e.isActive("callout"),
    }),
  });
  const b = (key: string, on: boolean | null, run: () => void, disabled = false) => (
    <button key={key} type="button" className="tool-btn" aria-pressed={on === null ? undefined : on} disabled={disabled}
      onMouseDown={(e) => e.preventDefault()} onClick={run}>
      {t(`teaching.tool.${key}`)}
    </button>
  );
  const c = () => editor.chain().focus();
  return (
    <div role="toolbar" aria-label={t("teaching.tool.label")} className="teaching-toolbar">
      {b("h2", s.h2, () => c().toggleHeading({ level: 2 }).run())}
      {b("h3", s.h3, () => c().toggleHeading({ level: 3 }).run())}
      {b("bold", s.bold, () => c().toggleBold().run())}
      {b("italic", s.italic, () => c().toggleItalic().run())}
      {b("underline", s.underline, () => c().toggleUnderline().run())}
      {b("strike", s.strike, () => c().toggleStrike().run())}
      {b("bullet", s.bullet, () => c().toggleBulletList().run())}
      {b("ordered", s.ordered, () => c().toggleOrderedList().run())}
      {b("quote", s.quote, () => c().toggleBlockquote().run())}
      {b("link", s.link, onLink)}
      {b("image", null, onImage)}
      {!s.table && b("table", null, () => c().insertTable({ rows: 3, cols: 3, withHeaderRow: true }).run())}
      {s.table && b("addRow", null, () => c().addRowAfter().run())}
      {s.table && b("addColumn", null, () => c().addColumnAfter().run())}
      {s.table && b("deleteRow", null, () => c().deleteRow().run())}
      {s.table && b("deleteColumn", null, () => c().deleteColumn().run())}
      {s.table && b("deleteTable", null, () => c().deleteTable().run())}
      {b("line", null, () => c().setHorizontalRule().run())}
      {b("math", null, () => onOpen("math"))}
      {b("video", null, () => onOpen("video"))}
      {b("file", null, () => onOpen("file"))}
      {b("box", s.box, () => onOpen("box"))}
      {htmlAllowed && b("html", null, () => onOpen("html"))}
      {b("undo", null, () => c().undo().run(), !s.undo)}
      {b("redo", null, () => c().redo().run(), !s.redo)}
    </div>
  );
}

function LinkDialog({ open, editor, onClose }: { open: boolean; editor: Editor; onClose: () => void }) {
  const { t } = useTranslation();
  const [url, setUrl] = useState("");
  const [bad, setBad] = useState(false);
  useEffect(() => {
    if (open) {
      setUrl(String(editor.getAttributes("link").href ?? "https://"));
      setBad(false);
    }
  }, [open, editor]);
  function apply() {
    const v = url.trim();
    if (!LINK.test(v)) return setBad(true);
    editor.chain().focus().extendMarkRange("link").setLink({ href: v }).run();
    onClose();
  }
  function remove() {
    editor.chain().focus().extendMarkRange("link").unsetLink().run();
    onClose();
  }
  return (
    <Modal open={open} onClose={onClose} title={t("teaching.link.title")}
      footer={<>
        {editor.isActive("link") && <SpButton variant="secondary" onClick={remove}>{t("teaching.link.remove")}</SpButton>}
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton onClick={apply}>{t("teaching.link.apply")}</SpButton>
      </>}>
      <div className="field">
        <label htmlFor="link-url">{t("teaching.link.url")}</label>
        <SpInput id="link-url" value={url} onChange={(e) => (setUrl(e.target.value), setBad(false))} aria-invalid={bad}
          aria-describedby="link-help" inputMode="url" />
        <small id="link-help">{t("teaching.link.help")}</small>
        {bad && <p role="alert" className="error-text">{t("teaching.error.link_invalid")}</p>}
      </div>
    </Modal>
  );
}

function ImageDialog({ open, onClose, upload }: { open: boolean; onClose: () => void; upload: (f: File, alt: string) => Promise<void> }) {
  const { t } = useTranslation();
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [alt, setAlt] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (open) {
      setFile(null);
      setAlt("");
      setError(null);
    }
  }, [open]);
  async function go() {
    if (!file || !alt.trim()) return setError("teaching.image.needBoth");
    setBusy(true);
    try {
      await upload(file, alt.trim());
      onClose();
    } catch (e) {
      setError(teachingErrorKey(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal open={open} onClose={onClose} title={t("teaching.image.title")}
      footer={<>
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton onClick={() => void go()} disabled={busy}>{busy ? t("common.saving") : t("teaching.image.add")}</SpButton>
      </>}>
      <div className="field">
        <label htmlFor="image-file">{t("teaching.image.file")}</label>
        <input ref={fileRef} id="image-file" type="file" accept=".png,.jpg,.jpeg,.gif,.webp"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)} aria-describedby="image-help" />
        <small id="image-help">{t("teaching.image.help")}</small>
      </div>
      <div className="field">
        <label htmlFor="image-alt">{t("teaching.image.alt")}</label>
        <SpInput id="image-alt" value={alt} maxLength={300} onChange={(e) => setAlt(e.target.value)} aria-describedby="alt-help" />
        <small id="alt-help">{t("teaching.image.altHelp")}</small>
      </div>
      {error && <p role="alert" className="error-text">{t(error)}</p>}
    </Modal>
  );
}
