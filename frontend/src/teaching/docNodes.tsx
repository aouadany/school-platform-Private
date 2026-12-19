import { useTranslation } from "react-i18next";
import { Node, NodeViewContent, NodeViewWrapper, ReactNodeViewRenderer, type NodeViewProps } from "@tiptap/react";

import { MathView } from "./maths";

/** Group 8a: the document editor's own elements (docs/GROUP-8-PLAN.md decision 2). Each is stored as a node of the
 *  editor's JSON with a few attributes (the server checks them: app/teaching_page.py). In the editor, formulas show as
 *  maths, the others as cards with Edit / Remove buttons (a video or an HTML block does not play while you write). */

export interface DocNodeOptions {
  /** Open the dialog that edits the node at ``pos``. */
  onEdit: (name: string, pos: number, attrs: Record<string, unknown>) => void;
  /** The name of a course file (attachment cards). */
  fileName: (id: string) => string | null;
}

const noop: DocNodeOptions = { onEdit: () => undefined, fileName: () => null };

function editAt(props: NodeViewProps) {
  const pos = props.getPos();
  if (typeof pos === "number") (props.extension.options as DocNodeOptions).onEdit(props.node.type.name, pos, props.node.attrs);
}

function InlineMathView(props: NodeViewProps) {
  const { t } = useTranslation();
  return (
    <NodeViewWrapper as="span" className={`doc-atom doc-atom--inline${props.selected ? " is-selected" : ""}`}>
      <button type="button" className="doc-math-edit" contentEditable={false} aria-label={t("doc.math.edit")}
        onClick={() => editAt(props)}>
        <MathView latex={String(props.node.attrs.latex ?? "")} />
      </button>
    </NodeViewWrapper>
  );
}

function CardView(props: NodeViewProps) {
  const { t } = useTranslation();
  const a = props.node.attrs;
  const name = props.node.type.name;
  const opts = props.extension.options as DocNodeOptions;
  let body;
  if (name === "mathBlock") body = <MathView latex={String(a.latex ?? "")} display="block" />;
  else if (name === "video") body = <p>▶ {t(`doc.video.card.${String(a.provider)}`, { title: String(a.title ?? "") })}</p>;
  else if (name === "attachment") body = <p>📎 {opts.fileName(String(a.fileId ?? "")) ?? t("doc.file.missing")}</p>;
  else body = <p>⟨/⟩ {t("doc.html.card", { title: String(a.title ?? "") })}</p>;
  return (
    <NodeViewWrapper className={`doc-atom doc-card${props.selected ? " is-selected" : ""}`} data-kind={name}>
      <div contentEditable={false} className="doc-card-row">
        <div className="doc-card-body">{body}</div>
        <div className="doc-card-actions">
          {name !== "attachment" && (
            <button type="button" className="tool-btn" onClick={() => editAt(props)}>{t("doc.edit")}</button>
          )}
          <button type="button" className="tool-btn" onClick={() => props.deleteNode()}>{t("doc.remove")}</button>
        </div>
      </div>
    </NodeViewWrapper>
  );
}

function CalloutView(props: NodeViewProps) {
  const { t } = useTranslation();
  const tone = String(props.node.attrs.tone ?? "note");
  const icon = tone === "tip" ? "💡" : tone === "warning" ? "⚠️" : "ℹ️";
  return (
    <NodeViewWrapper as="aside" className={`doc-callout doc-callout--${tone}`}>
      <p className="doc-callout-label" contentEditable={false}>
        <span aria-hidden="true">{icon} </span><strong>{t(`doc.box.${tone}`)}</strong>{" "}
        <button type="button" className="tool-btn" onClick={() => editAt(props)}>{t("doc.box.change")}</button>
      </p>
      <NodeViewContent />
    </NodeViewWrapper>
  );
}

const attr = (fallback: unknown = null) => ({ default: fallback, rendered: false });

export const MathInline = Node.create<DocNodeOptions>({
  name: "math",
  group: "inline",
  inline: true,
  atom: true,
  selectable: true,
  addOptions: () => noop,
  addAttributes: () => ({ latex: attr("") }),
  parseHTML: () => [{ tag: "span[data-math]" }],
  renderHTML: () => ["span", { "data-math": "" }],
  addNodeView: () => ReactNodeViewRenderer(InlineMathView),
});

export const MathBlock = Node.create<DocNodeOptions>({
  name: "mathBlock",
  group: "block",
  atom: true,
  addOptions: () => noop,
  addAttributes: () => ({ latex: attr("") }),
  parseHTML: () => [{ tag: "div[data-math-block]" }],
  renderHTML: () => ["div", { "data-math-block": "" }],
  addNodeView: () => ReactNodeViewRenderer(CardView),
});

export const Video = Node.create<DocNodeOptions>({
  name: "video",
  group: "block",
  atom: true,
  addOptions: () => noop,
  addAttributes: () => ({ provider: attr(), videoId: attr(), title: attr("") }),
  parseHTML: () => [{ tag: "div[data-video]" }],
  renderHTML: () => ["div", { "data-video": "" }],
  addNodeView: () => ReactNodeViewRenderer(CardView),
});

export const Attachment = Node.create<DocNodeOptions>({
  name: "attachment",
  group: "block",
  atom: true,
  addOptions: () => noop,
  addAttributes: () => ({ fileId: attr() }),
  parseHTML: () => [{ tag: "div[data-attachment]" }],
  renderHTML: () => ["div", { "data-attachment": "" }],
  addNodeView: () => ReactNodeViewRenderer(CardView),
});

export const HtmlBlock = Node.create<DocNodeOptions>({
  name: "htmlBlock",
  group: "block",
  atom: true,
  addOptions: () => noop,
  addAttributes: () => ({ html: attr(""), title: attr(""), height: attr(400), embedId: attr() }),
  parseHTML: () => [{ tag: "div[data-html-block]" }],
  renderHTML: () => ["div", { "data-html-block": "" }],
  addNodeView: () => ReactNodeViewRenderer(CardView),
});

export const Callout = Node.create<DocNodeOptions>({
  name: "callout",
  group: "block",
  content: "block+",
  defining: true,
  addOptions: () => noop,
  addAttributes: () => ({ tone: attr("note") }),
  parseHTML: () => [{ tag: "aside[data-callout]" }],
  renderHTML: () => ["aside", { "data-callout": "" }, 0],
  addNodeView: () => ReactNodeViewRenderer(CalloutView),
});

/** The attributes the server keeps for each new element (embedId is set by the server from the HTML). */
export const DOC_ATTRS: Record<string, string[]> = {
  math: ["latex"], mathBlock: ["latex"], video: ["provider", "videoId", "title"], attachment: ["fileId"],
  callout: ["tone"], htmlBlock: ["html", "title", "height"],
};

/** A video's provider and id from a YouTube or Vimeo address, or null. */
export function parseVideo(url: string): { provider: "youtube" | "vimeo"; videoId: string } | null {
  let u: URL;
  try {
    u = new URL(url.trim());
  } catch {
    return null;
  }
  if (u.protocol !== "https:") return null;
  const host = u.hostname.replace(/^www\.|^m\./, "");
  const yt = /^[A-Za-z0-9_-]{11}$/;
  if (host === "youtube.com" || host === "youtube-nocookie.com") {
    const v = u.searchParams.get("v");
    if (u.pathname === "/watch" && v && yt.test(v)) return { provider: "youtube", videoId: v };
    const m = u.pathname.match(/^\/(?:embed|shorts|live)\/([A-Za-z0-9_-]{11})\/?$/);
    if (m) return { provider: "youtube", videoId: m[1] };
  }
  if (host === "youtu.be") {
    const id = u.pathname.slice(1).replace(/\/$/, "");
    if (yt.test(id)) return { provider: "youtube", videoId: id };
  }
  if (host === "vimeo.com" || host === "player.vimeo.com") {
    const m = u.pathname.match(/^\/(?:video\/)?([0-9]{1,12})\/?$/);
    if (m) return { provider: "vimeo", videoId: m[1] };
  }
  return null;
}
