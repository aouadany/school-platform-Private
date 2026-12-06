# Design system (frontend/src/shared)

Brought over from LearnStick's design system (see docs/REUSE-FROM-LEARNSTICK.md), renamed `sp-*`. LearnStick's own
design-system spec document was not carried over; this page describes what is in the code. The page that shows every
primitive is `frontend/src/shared/primitives/StyleGuide.tsx` (the app's only screen until group 2).

- **Themes:** Paper (light, default) and Slate (dark), `<html data-theme="paper|slate">`, chosen with the header switch,
  kept in this browser (`localStorage` key `sp-theme`), applied before first paint by `public/theme-init.js`.
- **Tokens:** `--sp-*` CSS variables in `theme.css` (colour, radius, space, shadow); `design-system.css` loads last.
  `--sp-teal-ink` is teal for text (4.5:1 on its tint); `--sp-teal` is for fills and borders.
- **Primitives:** SpButton (primary / secondary / tertiary), SpCard, SpChip, SpBadge (the only fully round shape),
  SpCode, SpEyebrow, SpInput / SpSelect, SpSegmented, SpToggle, SpProgressBar, Sparkline; Modal (focus kept inside,
  Escape closes, focus returns to the opener); ThemeSwitcher; LanguageSwitcher.
- **Rules:** logical CSS properties only (a test fails on `left`/`right`/`margin-left`...); clickable controls use the
  10px control radius, never the pill; no colour alone for state (toggle shows On/Off, segmented shows a tick).
- **Languages:** EN, FR, AR. Strings in `locales/en.ts`, `fr.ts`, `ar.ts`; Arabic falls back to English for missing keys
  and is pending native review. `ARABIC_ENABLED` (features.ts) shows or hides Arabic. `dir` and `lang` follow the language.
  Arabic fonts load only while the interface is Arabic.
- **Contrast (measured in the browser on the style-guide page, computed colours, 2026-12-06):** lowest text ratio
  Paper 4.63:1, Slate 4.73:1 (WCAG 2.2 AA needs 4.5:1). Re-measure when new components are added.
