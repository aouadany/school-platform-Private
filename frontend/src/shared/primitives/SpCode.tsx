/** A code (objective, misconception, book code): JetBrains Mono, small and muted, inside <bdi> so it stays an
 *  isolated left-to-right island in Arabic text (design V3). */
export function SpCode({ children }: { children: string }) {
  return (
    <bdi className="sp-code" dir="ltr">
      {children}
    </bdi>
  );
}
