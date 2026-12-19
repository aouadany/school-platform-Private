import { createElement, useEffect, useState, type ReactNode } from "react";

/** Group 8a: maths in documents. A formula is stored as LaTeX (checked by the server: app/teaching_page.py keeps the
 *  same list of allowed commands). It is shown as MathML, which the browser draws itself and screen readers read.
 *  MathLive (MIT, the same library as LearnStick) turns LaTeX into MathML TEXT; this file then builds React elements
 *  from that text, tag by tag, from an allowed list: no innerHTML (CLAUDE.md rule 9). */

export const LATEX_COMMANDS = new Set(`
frac dfrac tfrac cfrac sqrt root binom dbinom tbinom over choose
left right middle big Big bigg Bigg bigl bigr Bigl Bigr
sum prod coprod int iint iiint oint lim limsup liminf max min sup inf det gcd deg dim exp ln log lg sin cos tan cot sec csc
arcsin arccos arctan sinh cosh tanh coth arg ker hom Pr mod bmod pmod
alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi omicron pi varpi rho varrho sigma
varsigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega
pm mp times div cdot ast star circ bullet cap cup setminus wedge vee oplus ominus otimes oslash odot dagger
le leq ge geq neq ne approx equiv sim simeq cong propto ll gg prec succ subset supset subseteq supseteq in notin ni
perp parallel mid nmid models vdash
to gets rightarrow leftarrow Rightarrow Leftarrow leftrightarrow Leftrightarrow longrightarrow longleftarrow
Longrightarrow Longleftarrow longleftrightarrow iff implies uparrow downarrow mapsto rightleftharpoons
leftrightharpoons xrightarrow xleftarrow nearrow searrow
infty partial nabla forall exists nexists emptyset varnothing neg lnot angle measuredangle triangle square degree
prime hbar ell Re Im aleph wp therefore because ldots cdots vdots ddots dots dotsc dotsb
vec overrightarrow overleftarrow overline underline hat widehat tilde widetilde bar dot ddot overbrace underbrace
overset underset stackrel boxed cancel bcancel xcancel
text mathrm mathbf mathit mathsf mathtt mathbb mathcal mathfrak textbf textit operatorname
quad qquad enspace thinspace negthinspace
begin end matrix pmatrix bmatrix vmatrix Vmatrix cases array aligned
lbrace rbrace langle rangle lfloor rfloor lceil rceil vert Vert lvert rvert lVert rVert backslash
displaystyle textstyle scriptstyle
ohm micro celsius percent
`.split(/\s+/).filter(Boolean));
const ENVIRONMENTS = new Set(["matrix", "pmatrix", "bmatrix", "vmatrix", "Vmatrix", "cases", "array", "aligned"]);

/** Why a formula would be refused (a translation key and the command), or null when it is fine. */
export function latexProblem(latex: string): { key: string; command?: string } | null {
  const v = latex.trim();
  if (!v || v.length > 2000) return { key: "doc.math.errorLength" };
  if (/[$#\u0000]/.test(v)) return { key: "doc.math.errorSign" };
  for (const m of v.matchAll(/\\([A-Za-z]+|.)/g)) {
    if (/^[A-Za-z]+$/.test(m[1]) && !LATEX_COMMANDS.has(m[1])) return { key: "doc.math.errorCommand", command: m[1] };
  }
  for (const m of v.matchAll(/\\(?:begin|end)\{([^}]*)\}/g)) {
    if (!ENVIRONMENTS.has(m[1])) return { key: "doc.math.errorLayout" };
  }
  return null;
}

/** Ready expressions for the maths palette: the label is what the button shows, the key names it for screen readers. */
export const PALETTE: { key: string; label: string; latex: string }[] = [
  { key: "fraction", label: "a⁄b", latex: "\\frac{#?}{#?}" },
  { key: "power", label: "xⁿ", latex: "#?^{#?}" },
  { key: "index", label: "xᵢ", latex: "#?_{#?}" },
  { key: "sqrt", label: "√", latex: "\\sqrt{#?}" },
  { key: "root", label: "ⁿ√", latex: "\\sqrt[#?]{#?}" },
  { key: "plusMinus", label: "±", latex: "\\pm" },
  { key: "times", label: "×", latex: "\\times" },
  { key: "divide", label: "÷", latex: "\\div" },
  { key: "le", label: "≤", latex: "\\le" },
  { key: "ge", label: "≥", latex: "\\ge" },
  { key: "ne", label: "≠", latex: "\\ne" },
  { key: "approx", label: "≈", latex: "\\approx" },
  { key: "pi", label: "π", latex: "\\pi" },
  { key: "delta", label: "Δ", latex: "\\Delta" },
  { key: "angle", label: "∠", latex: "\\angle" },
  { key: "degree", label: "°", latex: "^{\\circ}" },
  { key: "vector", label: "v⃗", latex: "\\vec{#?}" },
  { key: "sum", label: "∑", latex: "\\sum_{#?}^{#?}" },
  { key: "integral", label: "∫", latex: "\\int_{#?}^{#?}" },
  { key: "limit", label: "lim", latex: "\\lim_{#? \\to #?}" },
  { key: "ohm", label: "Ω", latex: "\\Omega" },
  { key: "speed", label: "m/s", latex: "\\mathrm{m/s}" },
  { key: "acceleration", label: "m/s²", latex: "\\mathrm{m/s^{2}}" },
  { key: "newton", label: "N", latex: "\\mathrm{N}" },
  { key: "joule", label: "J", latex: "\\mathrm{J}" },
  { key: "celsius", label: "°C", latex: "^{\\circ}\\mathrm{C}" },
  { key: "water", label: "H₂O", latex: "\\mathrm{H_{2}O}" },
  { key: "reaction", label: "→", latex: "\\rightarrow" },
  { key: "equilibrium", label: "⇌", latex: "\\rightleftharpoons" },
];

/** The palette's text for a field without MathLive (the "#?" place-holders become empty groups). */
export function plain(latex: string): string {
  return latex.replace(/#\?/g, "");
}

// --- LaTeX -> MathML (MathLive, loaded only when a page shows maths) -----------------------------------------------------

type Convert = (latex: string) => string;
let converter: Promise<Convert> | null = null;

function loadConverter(): Promise<Convert> {
  if (!converter) {
    converter = import("mathlive/ssr").then((m) => (latex: string) => m.convertLatexToMathMl(latex));
  }
  return converter;
}

const TAGS = new Set(["math", "mi", "mn", "mo", "ms", "mtext", "mspace", "mrow", "mfrac", "msqrt", "mroot", "mstyle", "merror",
  "mpadded", "mphantom", "msub", "msup", "msubsup", "munder", "mover", "munderover", "mtable", "mtr", "mtd", "mmultiscripts",
  "mprescripts", "none", "menclose", "semantics"]);
const ATTRS = new Set(["mathvariant", "accent", "accentunder", "stretchy", "fence", "separator", "lspace", "rspace", "width",
  "height", "depth", "columnalign", "rowalign", "columnspacing", "rowspacing", "displaystyle", "scriptlevel", "notation",
  "linethickness", "form", "largeop", "movablelimits", "symmetric", "minsize", "maxsize", "display", "columnlines", "rowlines",
  "frame"]);
const SAFE_VALUE = /^[\w\s.%#+-]{0,100}$/;

/** React elements from MathML text, keeping only the allowed tags and attributes (any other element is dropped with
 *  all its content). Exported for tests. */
export function mathElements(mathml: string, display: "block" | "inline"): ReactNode {
  const parsed = new DOMParser().parseFromString(
    `<math xmlns="http://www.w3.org/1998/Math/MathML">${mathml}</math>`, "application/xml");
  if (parsed.getElementsByTagName("parsererror").length) return null;
  let key = 0;
  const walk = (n: Node): ReactNode => {
    if (n.nodeType === 3) return n.nodeValue;
    if (n.nodeType !== 1) return null;
    const el = n as Element;
    const tag = el.localName;
    if (!TAGS.has(tag)) return null;
    const kids = Array.from(el.childNodes).map(walk);
    const props: Record<string, string | number> = { key: key++ };
    for (const a of Array.from(el.attributes)) {
      if (ATTRS.has(a.localName) && SAFE_VALUE.test(a.value)) props[a.localName] = a.value;
    }
    if (tag === "math") {
      props.display = display;
      props.dir = "ltr";
    }
    return createElement(tag, props, ...kids);
  };
  return walk(parsed.documentElement);
}

/** A formula on screen. Until MathLive is loaded (or if a formula cannot be drawn), the LaTeX is shown as text. */
export function MathView({ latex, display = "inline" }: { latex: string; display?: "block" | "inline" }) {
  const [tree, setTree] = useState<ReactNode>(null);
  useEffect(() => {
    let live = true;
    setTree(null);
    loadConverter().then((convert) => {
      if (live) setTree(mathElements(convert(latex), display));
    }).catch(() => undefined);
    return () => {
      live = false;
    };
  }, [latex, display]);
  // A formula reads left to right, also in an Arabic page (dir isolates it from the text around it).
  if (tree) return display === "block" ? <div className="doc-math-block" dir="ltr">{tree}</div> : <span className="doc-math" dir="ltr">{tree}</span>;
  return <code className="doc-math-source" dir="ltr">{latex}</code>;
}
