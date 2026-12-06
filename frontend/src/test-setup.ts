import { configure } from "@testing-library/react";

/** Refactor review TEST-3 (2026-11-10): `findBy*` / `waitFor` waited 1 s, which a loaded machine (the full suite, a
 *  build running beside it) sometimes exceeds before the next render; 5 s for every test. */
configure({ asyncUtilTimeout: 5000 });

// Node 26 ships its own (experimental) `localStorage` global, which can hide jsdom's. When the window has no
// working Storage, give it a small in-memory one so tests of "kept in this browser" behave like a real browser.
function hasStorage(): boolean {
  try {
    return typeof window.localStorage?.getItem === "function";
  } catch {
    return false;
  }
}
if (!hasStorage()) {
  const data = new Map<string, string>();
  const memory: Storage = {
    get length() {
      return data.size;
    },
    clear: () => data.clear(),
    getItem: (k) => (data.has(k) ? (data.get(k) as string) : null),
    key: (i) => Array.from(data.keys())[i] ?? null,
    removeItem: (k) => void data.delete(k),
    setItem: (k, v) => void data.set(k, String(v)),
  };
  Object.defineProperty(window, "localStorage", { value: memory, configurable: true });
}
