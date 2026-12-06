# Test list — group 1: design system + translations

**Build to check:** branch `work/reuse-1-design-translations`, run `npm run dev` inside `frontend/` and open
http://localhost:5173 (shows "Design system — primitives"). If the page title or text differs, you are on an old build.
**Accounts:** none (no sign-in yet). **Data:** none.

Report format: `# | Result (OK / Failed / Partly / Not reached) | What I saw | Screenshot`

| # | Where / what to do | Expected |
| --- | --- | --- |
| 1 | Open the page in a desktop browser. | Title "Design system — primitives"; a card with 4 buttons (Primary, Secondary, Tertiary, Disabled), 4 coloured chips, a Badge and the code ABC-1.1; a second card with a text field, A/B/C choice and an On/Off switch; a third with a progress bar and a small trend line. Paper (light) theme. |
| 2 | Click the moon button "Dark". | Page turns dark (Slate); the button now says "Light" with a sun. Reload: it stays dark. |
| 3 | Click "Français", then "English". | All visible words change (title, button "Fermer" in the dialog, theme button names). English comes back. |
| 4 | Click "العربية". | Page flips right-to-left (header and cards mirror); Arabic words shown for Theme, Language, Close; other text stays English (not yet translated). Arabic letters use a clean Arabic font. |
| 5 | Press Tab repeatedly from the top. | Every button, the text field, the A/B/C choice and the switch get a clearly visible focus ring, in order. |
| 6 | In the A/B/C choice press the arrow keys. | Selection moves and a tick appears next to the chosen letter (not colour alone). In Arabic mode the left/right arrows follow the mirrored order. |
| 7 | Press Space on the switch. | Switches between "On" and "Off" (words change, not just colour). |
| 8 | Click "Open a dialog". Press Tab several times. | Focus stays inside the dialog. Escape closes it and focus returns to "Open a dialog". The page behind cannot be clicked while it is open. |
| 9 | Narrow the window to 375 px (or use a phone). Do this in Paper and Slate. | No sideways scrolling; header wraps; cards stack in one column; buttons at least finger-size. |
| 10 | Repeat 9 in Arabic. | Same, mirrored. |
| 11 | Check text legibility in Paper and Slate, including the "Danger" and "Info" chips and the small SCHOOL PLATFORM label at the top. | All text readable; nothing washed out. (Measured: lowest contrast 4.63:1 Paper, 4.73:1 Slate.) |
| 12 | Slow connection / Arabic only: in the browser's network tab, load the page in English. | No request for `/fonts/arabic.css` until you choose Arabic. |

Covered by tests, skip: theme switch logic, the saved theme with blocked storage, dialog focus rules, Arabic fonts only when
Arabic, no `left`/`right` CSS, every CSS variable is defined, no pill-shaped clickable controls.
