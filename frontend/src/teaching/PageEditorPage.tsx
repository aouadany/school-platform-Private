import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";
import Image from "@tiptap/extension-image";
import { Table, TableCell, TableHeader, TableRow } from "@tiptap/extension-table";
import { EditorContent, useEditor, useEditorState, type Editor, type JSONContent } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";

import { useSchool } from "../schools/SchoolContext";
import { api, type PageDoc, type PageLanguage, type TeachingPage } from "../shared/api";
import { Modal } from "../shared/Modal";
import { SpButton, SpInput, SpSelect } from "../shared/primitives";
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
export function cleanDoc(n: JSONContent): PageDoc {
  const out: PageDoc = { type: n.type ?? "paragraph" };
  if (n.attrs) {
    const keep: Record<string, unknown> = {};
    const allowed: Record<string, string[]> = {
      heading: ["level"], orderedList: ["start", "type"], image: ["fileId", "alt"],
      tableHeader: ["colspan", "rowspan", "colwidth"], tableCell: ["colspan", "rowspan", "colwidth"],
    };
    for (const k of allowed[out.type] ?? []) {
      const v = n.attrs[k];
      if (v !== null && v !== undefined && v !== "") keep[k] = v;
    }
    if (out.type === "orderedList" && keep.start === 1) delete keep.start;
    if (Object.keys(keep).length) out.attrs = keep;
  }
  if (n.type === "text") {
    out.text = n.text ?? "";
    const marks = (n.marks ?? []).map((m) => (m.type === "link" ? { type: "link", attrs: { href: m.attrs?.href } } : { type: m.type }));
    if (marks.length) out.marks = marks;
  }
  if (n.content) out.content = n.content.map(cleanDoc);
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

  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        heading: { levels: [2, 3, 4] }, code: false, codeBlock: false,
        link: { openOnClick: false, autolink: false, protocols: ["mailto"], isAllowedUri: (url) => LINK.test(url) },
      }),
      CourseImage.configure({ inline: false, allowBase64: false }),
      Table.configure({ resizable: false }), TableRow, TableHeader, TableCell,
    ],
    content: "",
    editable: false,
    immediatelyRender: true,
    onUpdate: () => setStatus("changed"),
  });

  useEffect(() => {
    if (!current) return;
    let live = true;
    api.teaching.page(current.id, id, itemId).then((p) => {
      if (!live) return;
      setPage(p);
      setTitle(p.title);
      setLanguage(p.language);
      setImages(p.images);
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
      await api.teaching.patchItem(current.id, id, itemId, { title: title.trim(), payload: { language, doc: cleanDoc(editor.getJSON()) } });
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
  const doc = editor ? cleanDoc(editor.getJSON()) : null;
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
          <Toolbar editor={editor} onLink={() => setLinkOpen(true)} onImage={() => setImageOpen(true)} />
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
          <PageView doc={doc} language={language} mediaBase={page.media_base} images={images} />
        </div>
      )}
      {editor && (
        <LinkDialog open={linkOpen} editor={editor} onClose={() => setLinkOpen(false)} />
      )}
      {editor && page && current && (
        <ImageDialog open={imageOpen} onClose={() => setImageOpen(false)}
          upload={async (file, alt) => {
            const up = await api.teaching.upload(current.id, id, file, "image");
            setImages((m) => ({ ...m, [up.id]: up.path }));
            editor.chain().focus().insertContent({ type: "image", attrs: { src: page.media_base + up.path, alt, fileId: up.id } }).run();
            setStatus("changed");
          }} />
      )}
    </main>
  );
}

function Toolbar({ editor, onLink, onImage }: { editor: Editor; onLink: () => void; onImage: () => void }) {
  const { t } = useTranslation();
  const s = useEditorState({
    editor,
    selector: ({ editor: e }) => ({
      h2: e.isActive("heading", { level: 2 }), h3: e.isActive("heading", { level: 3 }), bold: e.isActive("bold"),
      italic: e.isActive("italic"), underline: e.isActive("underline"), strike: e.isActive("strike"),
      bullet: e.isActive("bulletList"), ordered: e.isActive("orderedList"), quote: e.isActive("blockquote"),
      link: e.isActive("link"), table: e.isActive("table"), undo: e.can().undo(), redo: e.can().redo(),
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
