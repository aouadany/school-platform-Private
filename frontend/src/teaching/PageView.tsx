import type { CSSProperties, ReactNode } from "react";

import type { PageDoc, PageLanguage } from "../shared/api";

/** Group 7a: shows a page written in the course builder. The page is the editor's JSON document (never HTML) and this
 *  renderer builds React elements from it, element by element, from a fixed list (CLAUDE.md rule 9: no innerHTML).
 *  Anything not on the list is skipped. Images come from the content server (`mediaBase` + the image's path); links
 *  open in a new tab, without the app as referrer. The page's language sets its direction (Arabic: right to left). */
export function PageView({ doc, language, mediaBase, images }: {
  doc: PageDoc;
  language: PageLanguage;
  mediaBase: string;
  images: Record<string, string>;
}) {
  return (
    <div className="page-view" lang={language} dir={language === "ar" ? "rtl" : "ltr"}>
      {children(doc, { mediaBase, images })}
    </div>
  );
}

interface Ctx {
  mediaBase: string;
  images: Record<string, string>;
}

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
