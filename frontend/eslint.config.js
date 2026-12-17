import tseslint from "typescript-eslint";

// Exactly ONE rule, scoped to test files, and it stays that way on purpose: this exists to close
// one specific, proven gap — see BACKLOG.md, "A shared TypeScript interface's required field
// breaks every fixture literal that constructs it" — not to be a general linting setup. An
// `as SomeType` assertion directly on an object literal skips the exact structural check
// (missing/excess required properties) that would otherwise catch a fixture silently drifting out
// of sync with the interface it claims to satisfy. Two fixtures did exactly that, for as long as
// nobody happened to touch the file, and nothing before this caught it. If broader linting is
// ever wanted, that is a deliberate decision with its own triage budget, not something this file
// should grow into by accident.
// `.vite/` is the dev server's dependency cache (git-ignored): never project code, so never linted.
export default tseslint.config({ ignores: [".vite/"] }, {
  files: ["**/*.test.ts", "**/*.test.tsx"],
  languageOptions: {
    parser: tseslint.parser,
    parserOptions: {
      ecmaFeatures: { jsx: true },
    },
  },
  plugins: {
    "@typescript-eslint": tseslint.plugin,
  },
  rules: {
    "@typescript-eslint/consistent-type-assertions": [
      "error",
      { assertionStyle: "as", objectLiteralTypeAssertions: "allow-as-parameter" },
    ],
  },
});
