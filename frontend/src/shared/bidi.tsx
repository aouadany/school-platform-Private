import type { ReactNode } from "react";

/**
 * Isolate an inherently left-to-right run — numbers, physics symbols/units, page references like
 * "p. 24", figure labels ("Figure 2.1"), objective codes ("MEC-1.1" / "في-1.1"), option letters
 * (A–D), and chunk labels ("C1") — inside text whose base direction may be RTL (Arabic).
 *
 * Without isolation these LTR tokens reorder or their brackets mirror against neighboring Arabic.
 * `<bdi>` opens a bidi isolate; `dir="ltr"` forces the run's base direction so it always reads
 * left-to-right and stays contiguous next to Arabic prose.
 */
export function Ltr({ children }: { children: ReactNode }) {
  return (
    <bdi dir="ltr" style={{ unicodeBidi: "isolate" }}>
      {children}
    </bdi>
  );
}
