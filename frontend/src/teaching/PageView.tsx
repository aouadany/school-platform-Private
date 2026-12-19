import type { CSSProperties, ReactNode } from "react";
import { useTranslation } from "react-i18next";

import type { PageDoc, PageFile, PageLanguage } from "../shared/api";
import { MathView } from "./maths";

/** Group 7a: shows a page written in the course builder. The page is the editor's JSON document (never HTML) and this
 *  renderer builds React elements from it, element by element, from a fixed list (CLAUDE.md rule 9: no innerHTML).
 *  Anything not on the list is skipped. Images come from the content server (`mediaBase` + the image's path); links
 *  open in a new tab, without the app as referrer. The page's language sets its direction (Arabic: right to left).
 *
 *  Group 8a adds: maths (MathML built by maths.tsx), videos (YouTube / Vimeo in their privacy mode, in a sandboxed
 *  frame), attachment cards (a course file, opened in a new tab from the content server or downloaded), boxes
 *  (note / tip / warning, icon AND word) and HTML blocks (the teacher's embed code, as its own page on the content server
 *  in a sandboxed frame; never mixed into the app's page). */
export function PageView({ doc, language, mediaBase, images, files = {}, htmlBlocks = true }: {
  doc: PageDoc;
  language: PageLanguage;
  mediaBase: string;
  images: Record<string, string>;
  files?: Record<string, PageFile>;
  htmlBlocks?: boolean;
}) {
  const { t } = useTranslation();
  return (
    <div className="page-view" lang={language} dir={language === "ar" ? "rtl" : "ltr"}>
      {children(doc, { mediaBase, images, files, htmlBlocks, t })}
    </div>
  );
}

interface Ctx {
  mediaBase: string;
  images: Record<string, string>;
  files: Record<string, PageFile>;
  htmlBlocks: boolean;
  t: (key: string, options?: Record<string, unknown>) => string;
}

/** The privacy-mode address of a video (built here from the stored id: no address is ever stored). */
export function videoSrc(provider: unknown, id: unknown): string | null {
  if (provider === "youtube" && typeof id === "string" && /^[A-Za-z0-9_-]{11}$/.test(id)) {
    return `https://www.youtube-nocookie.com/embed/${id}`;
  }
  if (provider === "vimeo" && typeof id === "string" && /^[0-9]{1,12}$/.test(id)) return `https://player.vimeo.com/video/${id}?dnt=1`;
  return null;
}

export function videoPage(provider: unknown, id: unknown): string | null {
  if (provider === "youtube" && typeof id === "string" && /^[A-Za-z0-9_-]{11}$/.test(id)) return `https://www.youtube.com/watch?v=${id}`;
  if (provider === "vimeo" && typeof id === "string" && /^[0-9]{1,12}$/.test(id)) return `https://vimeo.com/${id}`;
  return null;
}

export function fileSize(size: number): string {
  if (size >= 1024 * 1024) return `${(size / (1024 * 1024)).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(size / 1024))} KB`;
}

const TONE_ICON: Record<string, string> = { note: "ℹ️", tip: "💡", warning: "⚠️" };

function children(n: PageDoc, ctx: Ctx): ReactNode[] {
  return (n.content ?? []).map((c, i) => node(c, ctx, i));
}

const cellStyle: CSSProperties = { border: "1px solid var(--sp-border)", padding: "4px 8px", verticalAlign: "top" };

function align(n: PageDoc): CSSProperties | undefined {
  const a = n.attrs?.textAlign;
  if (a === "center") return { textAlign: "center" };
  if (a === "end" || a === "right") return { textAlign: "end" };
  return undefined;
}

function span(n: PageDoc): { colSpan?: number; rowSpan?: number } {
  const c = Number(n.attrs?.colspan ?? 1);
  const r = Number(n.attrs?.rowspan ?? 1);
  return { ...(c > 1 && c <= 10 ? { colSpan: c } : {}), ...(r > 1 && r <= 10 ? { rowSpan: r } : {}) };
}

function node(n: PageDoc, ctx: Ctx, key: number): ReactNode {
  const k = String(key);
  switch (n.type) {
    case "paragraph":
      return <p key={k} style={align(n)}>{children(n, ctx)}</p>;
    case "heading": {
      const level = Number(n.attrs?.level);
      if (level === 3) return <h3 key={k}>{children(n, ctx)}</h3>;
      if (level === 4) return <h4 key={k}>{children(n, ctx)}</h4>;
      return <h2 key={k}>{children(n, ctx)}</h2>;
    }
    case "bulletList":
      return <ul key={k}>{children(n, ctx)}</ul>;
    case "orderedList": {
      const start = Number(n.attrs?.start ?? 1);
      return <ol key={k} start={Number.isFinite(start) ? start : 1}>{children(n, ctx)}</ol>;
    }
    case "listItem":
      return <li key={k}>{children(n, ctx)}</li>;
    case "blockquote":
      return <blockquote key={k}>{children(n, ctx)}</blockquote>;
    case "hardBreak":
      return <br key={k} />;
    case "horizontalRule":
      return <hr key={k} />;
    case "image": {
      const id = String(n.attrs?.fileId ?? "");
      const path = ctx.images[id];
      if (!path) return null;
      const alt = typeof n.attrs?.alt === "string" ? n.attrs.alt : "";
      return <img key={k} src={ctx.mediaBase + path} alt={alt} style={{ maxInlineSize: "100%", blockSize: "auto" }} />;
    }
    case "table":
      return (
        <div key={k} style={{ overflowX: "auto" }}>
          <table style={{ borderCollapse: "collapse" }}><tbody>{children(n, ctx)}</tbody></table>
        </div>
      );
    case "tableRow":
      return <tr key={k}>{children(n, ctx)}</tr>;
    case "tableHeader":
      return <th key={k} scope="col" style={cellStyle} {...span(n)}>{children(n, ctx)}</th>;
    case "tableCell":
      return <td key={k} style={cellStyle} {...span(n)}>{children(n, ctx)}</td>;
    case "text":
      return text(n, k);
    case "math":
      return typeof n.attrs?.latex === "string" ? <MathView key={k} latex={n.attrs.latex} /> : null;
    case "mathBlock":
      return typeof n.attrs?.latex === "string" ? <MathView key={k} latex={n.attrs.latex} display="block" /> : null;
    case "video": {
      const src = videoSrc(n.attrs?.provider, n.attrs?.videoId);
      const page = videoPage(n.attrs?.provider, n.attrs?.videoId);
      const title = typeof n.attrs?.title === "string" ? n.attrs.title : "";
      if (!src || !page) return null;
      return (
        <figure key={k} className="doc-video">
          <div className="doc-video-frame">
            <iframe src={src} title={ctx.t("doc.video.frame", { title })} loading="lazy"
              sandbox="allow-scripts allow-same-origin allow-presentation allow-popups"
              allow="fullscreen; picture-in-picture; encrypted-media" referrerPolicy="strict-origin-when-cross-origin" />
          </div>
          <figcaption>
            {title} · <a href={page} target="_blank" rel="noopener noreferrer">{ctx.t(`doc.video.openOn.${String(n.attrs?.provider)}`)}</a>
          </figcaption>
        </figure>
      );
    }
    case "attachment": {
      const f = ctx.files[String(n.attrs?.fileId ?? "")];
      if (!f) return <p key={k} className="doc-file doc-file--missing">📎 {ctx.t("doc.file.missing")}</p>;
      const download = f.opens === "download";
      return (
        <p key={k} className="doc-file">
          <span aria-hidden="true">📎 </span>
          <a href={ctx.mediaBase + f.path} target="_blank" rel="noopener noreferrer">
            {ctx.t(download ? "doc.file.download" : "doc.file.open", { name: f.name })}
          </a>
          <small> · {f.ext.toUpperCase()} · {fileSize(f.size)}</small>
        </p>
      );
    }
    case "callout": {
      const tone = ["note", "tip", "warning"].includes(String(n.attrs?.tone)) ? String(n.attrs?.tone) : "note";
      return (
        <aside key={k} className={`doc-callout doc-callout--${tone}`} role="note" aria-label={ctx.t(`doc.box.${tone}`)}>
          <p className="doc-callout-label"><span aria-hidden="true">{TONE_ICON[tone]} </span><strong>{ctx.t(`doc.box.${tone}`)}</strong></p>
          {children(n, ctx)}
        </aside>
      );
    }
    case "htmlBlock": {
      const title = typeof n.attrs?.title === "string" ? n.attrs.title : "";
      const id = typeof n.attrs?.embedId === "string" && /^[0-9a-f]{32}$/.test(n.attrs.embedId) ? n.attrs.embedId : null;
      if (!ctx.htmlBlocks) return <p key={k} className="doc-html-off">{ctx.t("doc.html.off", { title })}</p>;
      if (!id) return <p key={k} className="doc-html-off">{ctx.t("doc.html.notSaved", { title })}</p>;
      const height = Number(n.attrs?.height);
      return (
        <iframe key={k} className="doc-html" src={`${ctx.mediaBase}embeds/${id}.html`} title={ctx.t("doc.html.frame", { title })}
          loading="lazy" referrerPolicy="no-referrer"
          sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-popups-to-escape-sandbox allow-presentation"
          allow="fullscreen" style={{ blockSize: Number.isFinite(height) && height >= 100 && height <= 1200 ? height : 400 }} />
      );
    }
    default:
      return null;
  }
}

function text(n: PageDoc, key: string): ReactNode {
  let out: ReactNode = n.text ?? "";
  for (const m of n.marks ?? []) {
    if (m.type === "bold") out = <strong>{out}</strong>;
    else if (m.type === "italic") out = <em>{out}</em>;
    else if (m.type === "underline") out = <u>{out}</u>;
    else if (m.type === "strike") out = <s>{out}</s>;
    else if (m.type === "link") {
      const href = typeof m.attrs?.href === "string" ? m.attrs.href : "";
      if (/^(https:\/\/|mailto:)/i.test(href)) {
        out = <a href={href} target="_blank" rel="noopener noreferrer">{out}</a>;
      }
    }
  }
  return <span key={key}>{out}</span>;
}
