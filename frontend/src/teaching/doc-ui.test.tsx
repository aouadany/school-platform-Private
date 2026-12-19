import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import { AuthProvider } from "../auth/AuthContext";
import i18n from "../shared/i18n";
import { setAccessToken, type Me, type PageDoc, type SchoolRow } from "../shared/api";
import { parseVideo } from "./docNodes";
import { latexProblem, mathElements, MathView } from "./maths";
import { cleanDoc, embedIdOf } from "./PageEditorPage";
import { PageView } from "./PageView";

// Group 8a: the document editor (maths, video, attached files, boxes, HTML blocks) and how pages show them.

describe("maths", () => {
  it("accepts the allowed commands and names the one that is refused", () => {
    expect(latexProblem("\\frac{1}{2} m v^{2} \\le \\sqrt{x} \\pm \\pi")).toBeNull();
    expect(latexProblem("\\begin{pmatrix} 1 & 0 \\end{pmatrix}")).toBeNull();
    expect(latexProblem("\\href{https://evil.example}{x}")).toEqual({ key: "doc.math.errorCommand", command: "href" });
    expect(latexProblem("$x$")?.key).toBe("doc.math.errorSign");
    expect(latexProblem("\\begin{evil}x\\end{evil}")?.key).toBe("doc.math.errorLayout");
    expect(latexProblem("  ")?.key).toBe("doc.math.errorLength");
  });

  it("builds MathML from an allowed list only: no script, no link, no event attribute", () => {
    const { container } = render(<span>{mathElements(
      '<mrow><mi onclick="x()" href="javascript:x" mathvariant="normal">a</mi><script>bad()</script><mo>+</mo>' +
      '<mfrac><mn>1</mn><mn>2</mn></mfrac><foreignObject><b>x</b></foreignObject></mrow>', "inline")}</span>);
    const math = container.querySelector("math")!;
    expect(math.namespaceURI).toBe("http://www.w3.org/1998/Math/MathML");
    expect(math.querySelector("mfrac")).toBeTruthy();
    const mi = math.querySelector("mi")!;
    expect(mi.getAttribute("mathvariant")).toBe("normal");
    expect(mi.getAttribute("onclick")).toBeNull();
    expect(mi.getAttribute("href")).toBeNull();
    expect(container.querySelector("script, b")).toBeNull();
    expect(container.textContent).not.toContain("bad()");
  });

  it("shows a formula as MathML once MathLive is loaded", async () => {
    const { container } = render(<MathView latex="\frac{a}{b}" display="block" />);
    await waitFor(() => expect(container.querySelector("math mfrac")).toBeTruthy());
    expect(container.querySelector("math")?.getAttribute("display")).toBe("block");
  });
});

describe("video links", () => {
  it("reads YouTube and Vimeo addresses, nothing else", () => {
    expect(parseVideo("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10")).toEqual({ provider: "youtube", videoId: "dQw4w9WgXcQ" });
    expect(parseVideo("https://youtu.be/dQw4w9WgXcQ")).toEqual({ provider: "youtube", videoId: "dQw4w9WgXcQ" });
    expect(parseVideo("https://www.youtube.com/shorts/dQw4w9WgXcQ")).toEqual({ provider: "youtube", videoId: "dQw4w9WgXcQ" });
    expect(parseVideo("https://vimeo.com/76979871")).toEqual({ provider: "vimeo", videoId: "76979871" });
    expect(parseVideo("http://www.youtube.com/watch?v=dQw4w9WgXcQ")).toBeNull();
    expect(parseVideo("https://evil.example/watch?v=dQw4w9WgXcQ")).toBeNull();
    expect(parseVideo("not a link")).toBeNull();
  });
});

describe("page renderer, 8a elements", () => {
  const doc: PageDoc = {
    type: "doc", content: [
      { type: "video", attrs: { provider: "youtube", videoId: "dQw4w9WgXcQ", title: "Forces in action" } },
      { type: "attachment", attrs: { fileId: "f2" } },
      { type: "attachment", attrs: { fileId: "f3" } },
      { type: "callout", attrs: { tone: "warning" }, content: [{ type: "paragraph", content: [{ type: "text", text: "Hot plate." }] }] },
      { type: "htmlBlock", attrs: { html: "<iframe></iframe>", title: "Graph", height: 420, embedId: "a".repeat(32) } },
    ],
  };
  const files = {
    f2: { path: "f2/Lab-sheet.pdf", name: "Lab sheet.pdf", ext: "pdf", size: 2048, opens: "viewer" as const },
    f3: { path: "f3/Plan.docx", name: "Plan.docx", ext: "docx", size: 5 * 1024 * 1024, opens: "download" as const },
  };

  it("video in privacy mode in a sandboxed frame, file cards, a box with a word, the HTML block from the content server", () => {
    const { container } = render(<PageView doc={doc} language="en" mediaBase="https://media.test/m/" images={{}} files={files} />);
    const video = screen.getByTitle("Video: Forces in action");
    expect(video.getAttribute("src")).toBe("https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ");
    expect(video.getAttribute("sandbox")).toContain("allow-scripts");
    expect(screen.getByRole("link", { name: "Open it on YouTube" }).getAttribute("href")).toBe("https://www.youtube.com/watch?v=dQw4w9WgXcQ");
    expect(screen.getByRole("link", { name: "Open Lab sheet.pdf" }).getAttribute("href")).toBe("https://media.test/m/f2/Lab-sheet.pdf");
    expect(screen.getByRole("link", { name: "Download Plan.docx" })).toBeTruthy();
    expect(screen.getByText(/5\.0 MB/)).toBeTruthy();
    const box = screen.getByRole("note", { name: "Warning" });
    expect(within(box).getByText("Warning")).toBeTruthy();
    expect(within(box).getByText("Hot plate.")).toBeTruthy();
    const html = screen.getByTitle("Embedded content: Graph");
    expect(html.getAttribute("src")).toBe(`https://media.test/m/embeds/${"a".repeat(32)}.html`);
    expect(html.getAttribute("sandbox")).toBeTruthy();
    expect(container.innerHTML).not.toContain("<iframe></iframe>");
  });

  it("when the school turned HTML blocks off, says so instead of showing the block", () => {
    render(<PageView doc={doc} language="en" mediaBase="https://media.test/m/" images={{}} files={files} htmlBlocks={false} />);
    expect(screen.queryByTitle("Embedded content: Graph")).toBeNull();
    expect(screen.getByText('Embedded content ("Graph") is turned off in this school.')).toBeTruthy();
  });

  it("the editor computes the same HTML block id as the server", async () => {
    // app/teaching_page.py embed_id: sha256 of the UTF-8 HTML, first 32 hex (the same value is checked in test_documents.py)
    expect(await embedIdOf("<b>x</b>")).toBe("e31e3a8eedaa655937bfed7e66be6af1");
  });

  it("the saved document keeps only the attributes the server accepts (no embed id, no address)", () => {
    const sent = cleanDoc({ type: "doc", content: [
      { type: "htmlBlock", attrs: { html: "<b>x</b>", title: "T", height: 300, embedId: "x" } },
      { type: "paragraph", content: [{ type: "math", attrs: { latex: "x^2", src: "y" } }] },
    ] });
    expect(sent.content?.[0].attrs).toEqual({ html: "<b>x</b>", title: "T", height: 300 });
    expect(sent.content?.[1].content?.[0].attrs).toEqual({ latex: "x^2" });
  });
});

// --- The editor --------------------------------------------------------------------------------------------------------------

const school: SchoolRow = { id: "sa", name: "School A", slug: null, active: true, arabic_enabled: true, brand_color: null, assets: [],
  my_roles: ["teacher"] };
const who: Me = {
  id: "u1", email: "t@example.test", role: "user", school_roles: ["teacher"], schools: [school], display_name: "Tia Teacher",
  first_name: "Tia", last_name: "Teacher", username: null, email_unverified: false, must_change_password: false,
};
const API = "/api/schools/sa/teaching";
let calls: { method: string; url: string; body: unknown }[];
let htmlBlocks = true;

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

beforeEach(() => {
  setAccessToken(null);
  window.localStorage.clear();
  calls = [];
  htmlBlocks = true;
  void i18n.changeLanguage("en");
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = typeof init?.body === "string" ? JSON.parse(init.body) : init?.body;
    calls.push({ method, url, body });
    if (url === "/api/auth/refresh") return json(200, { access_token: "t", idle_timeout_seconds: null });
    if (url === "/api/auth/me") return json(200, who);
    if (url === `${API}/courses/c1/items/p1/page`) {
      return json(200, { id: "p1", title: "Forces", language: "en", can_edit: true, media_base: "https://media.test/m/", images: {},
        files: {}, html_blocks: htmlBlocks, doc: { type: "doc", content: [{ type: "paragraph", content: [{ type: "text", text: "Start" }] }] } });
    }
    if (url === `${API}/courses/c1/items/p1` && method === "PATCH") return json(200, { id: "p1", kind: "page" });
    if (url === `${API}/courses/c1/files` && method === "POST") {
      return json(201, { id: "f9", name: "Lab sheet.pdf", ext: "pdf", size: 1000, kind: "file", path: "f9/Lab-sheet.pdf" });
    }
    return json(404, { detail: "unknown" });
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function openEditor() {
  return render(
    <MemoryRouter initialEntries={["/courses/c1/pages/p1"]}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>,
  );
}

async function saved(): Promise<PageDoc> {
  fireEvent.click(screen.getByRole("button", { name: "Save the page" }));
  await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
  return (calls.find((c) => c.method === "PATCH")?.body as { payload: { doc: PageDoc } }).payload.doc;
}

describe("document editor", { timeout: 30_000 }, () => {
  it("adds a formula: a refused command is named, then the formula is saved as LaTeX", async () => {
    openEditor();
    const bar = await screen.findByRole("toolbar", { name: "Formatting" });
    fireEvent.click(within(bar).getByRole("button", { name: "Formula" }));
    const dialog = await screen.findByRole("dialog", { name: "Add a formula" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Fraction" }));
    expect((within(dialog).getByLabelText("LaTeX (for those who know it)") as HTMLTextAreaElement).value).toBe("\\frac{}{}");
    fireEvent.change(within(dialog).getByLabelText("LaTeX (for those who know it)"), { target: { value: "\\href{x}{y}" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add the formula" }));
    expect(await within(dialog).findByText("This command is not allowed in a formula: \\href.")).toBeTruthy();
    fireEvent.change(within(dialog).getByLabelText("LaTeX (for those who know it)"), { target: { value: "F = m \\times a" } });
    fireEvent.click(within(dialog).getByLabelText("Show it on its own line, centred"));
    fireEvent.click(within(dialog).getByRole("button", { name: "Add the formula" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Add a formula" })).toBeNull());
    const doc = await saved();
    expect(JSON.stringify(doc)).toContain('{"type":"mathBlock","attrs":{"latex":"F = m \\\\times a"}}');
  });

  it("puts a paragraph in a box, changes its kind, takes it out again", async () => {
    openEditor();
    const bar = await screen.findByRole("toolbar", { name: "Formatting" });
    fireEvent.click(within(bar).getByRole("button", { name: "Box" }));
    let dialog = await screen.findByRole("dialog", { name: "Box" });
    fireEvent.change(within(dialog).getByLabelText("Kind of box"), { target: { value: "tip" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Put in a box" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Box" })).toBeNull());
    expect(await screen.findByText("Tip")).toBeTruthy();
    const doc = await saved();
    expect(doc.content?.[0]).toEqual({ type: "callout", attrs: { tone: "tip" }, content: [{ type: "paragraph", content: [{ type: "text", text: "Start" }] }] });
    fireEvent.click(screen.getByRole("button", { name: "Change" }));
    dialog = await screen.findByRole("dialog", { name: "Box" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Take out of the box" }));
    await waitFor(() => expect(screen.queryByText("Tip")).toBeNull());
  });

  it("adds a video from its link, then an attached file after it", async () => {
    openEditor();
    const bar = await screen.findByRole("toolbar", { name: "Formatting" });
    fireEvent.click(within(bar).getByRole("button", { name: "Video" }));
    let dialog = await screen.findByRole("dialog", { name: "Add a video" });
    fireEvent.change(within(dialog).getByLabelText("Video link"), { target: { value: "https://evil.example/v" } });
    fireEvent.change(within(dialog).getByLabelText("Title"), { target: { value: "Forces in action" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add the video" }));
    expect(await within(dialog).findByText("Paste the address of a YouTube or Vimeo video (starting with https://).")).toBeTruthy();
    fireEvent.change(within(dialog).getByLabelText("Video link"), { target: { value: "https://youtu.be/dQw4w9WgXcQ" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add the video" }));
    expect(await screen.findByText(/YouTube video: Forces in action/)).toBeTruthy();

    fireEvent.click(within(bar).getByRole("button", { name: "File" }));
    dialog = await screen.findByRole("dialog", { name: "Attach a file" });
    const file = new File(["%PDF-1.4"], "Lab sheet.pdf", { type: "application/pdf" });
    fireEvent.change(within(dialog).getByLabelText("File"), { target: { files: [file] } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Attach the file" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Attach a file" })).toBeNull());
    expect(screen.getByText("📎 Lab sheet.pdf")).toBeTruthy();
    expect(screen.queryByText(/no longer in the course/)).toBeNull();

    const doc = await saved();
    const kinds = (doc.content ?? []).map((n) => n.type);
    expect(kinds).toContain("video");
    expect(doc.content?.find((n) => n.type === "video")?.attrs).toEqual({ provider: "youtube", videoId: "dQw4w9WgXcQ", title: "Forces in action" });
    expect(doc.content?.find((n) => n.type === "attachment")?.attrs).toEqual({ fileId: "f9" });
    expect(calls.find((c) => c.url === `${API}/courses/c1/files`)).toBeTruthy();
  });

  it("an HTML block needs a title; the button is not offered when the school turned blocks off", async () => {
    const first = openEditor();
    const bar = await screen.findByRole("toolbar", { name: "Formatting" });
    fireEvent.click(within(bar).getByRole("button", { name: "HTML" }));
    const dialog = await screen.findByRole("dialog", { name: "Add an HTML block" });
    expect(within(dialog).getByText("The site you embed sees each student's visit. Only paste codes from sites you trust.")).toBeTruthy();
    fireEvent.change(within(dialog).getByLabelText("HTML code"), { target: { value: '<iframe src="https://www.geogebra.org/x"></iframe>' } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add the HTML block" }));
    expect(await within(dialog).findByText("Write a title for the block.")).toBeTruthy();
    fireEvent.change(within(dialog).getByLabelText("Title"), { target: { value: "Graph" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add the HTML block" }));
    expect(await screen.findByText(/HTML block: Graph/)).toBeTruthy();
    const doc = await saved();
    expect(doc.content?.find((n) => n.type === "htmlBlock")?.attrs).toEqual({ html: '<iframe src="https://www.geogebra.org/x"></iframe>', title: "Graph", height: 400 });
    first.unmount();

    htmlBlocks = false;
    openEditor();
    const bar2 = await screen.findByRole("toolbar", { name: "Formatting" });
    expect(within(bar2).getByRole("button", { name: "Formula" })).toBeTruthy();
    expect(within(bar2).queryByRole("button", { name: "HTML" })).toBeNull();
  });
});
