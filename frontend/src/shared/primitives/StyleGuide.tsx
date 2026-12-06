import { useState } from "react";
import { useTranslation } from "react-i18next";

import { LanguageSwitcher } from "../LanguageSwitcher";
import { Modal } from "../Modal";
import { ThemeSwitcher } from "../ThemeSwitcher";
import {
  Sparkline,
  SpBadge,
  SpButton,
  SpCard,
  SpChip,
  SpCode,
  SpEyebrow,
  SpInput,
  SpProgressBar,
  SpSegmented,
  SpToggle,
} from "./index";

/** The design-system page: every shared primitive in the current theme and language. Neutral sample content only. */
export function StyleGuide() {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [seg, setSeg] = useState<"a" | "b" | "c">("a");
  const [on, setOn] = useState(true);

  return (
    <main style={{ padding: "var(--sp-space-5, 24px)", maxInlineSize: 960, marginInline: "auto" }}>
      <header style={{ display: "flex", flexWrap: "wrap", gap: 12, justifyContent: "space-between", alignItems: "center" }}>
        <SpEyebrow dot>{t("brand")}</SpEyebrow>
        <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
          <LanguageSwitcher arabic />
          <ThemeSwitcher />
        </div>
      </header>
      <h1>{t("styleGuide.title")}</h1>
      <p>{t("styleGuide.intro")}</p>

      <div style={{ display: "grid", gap: 16, gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))" }}>
        <SpCard hero>
          <h2>{t("theme.label")}</h2>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            <SpButton>Primary</SpButton>
            <SpButton variant="secondary">Secondary</SpButton>
            <SpButton variant="tertiary">Tertiary</SpButton>
            <SpButton disabled>Disabled</SpButton>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBlockStart: 12 }}>
            <SpChip tone="info">Info</SpChip>
            <SpChip tone="pending">Pending</SpChip>
            <SpChip tone="success">Success</SpChip>
            <SpChip tone="danger">Danger</SpChip>
            <SpBadge tone="neutral">Badge</SpBadge>
            <SpCode>ABC-1.1</SpCode>
          </div>
        </SpCard>

        <SpCard>
          <label htmlFor="sg-name">{t("language.label")}</label>
          <SpInput id="sg-name" placeholder="…" />
          <div style={{ marginBlockStart: 12 }}>
            <SpSegmented
              ariaLabel="Segmented"
              value={seg}
              onChange={setSeg}
              options={[
                { value: "a", label: "A" },
                { value: "b", label: "B" },
                { value: "c", label: "C" },
              ]}
            />
          </div>
          <div style={{ marginBlockStart: 12 }}>
            <SpToggle checked={on} onChange={setOn} label="Toggle" onText="On" offText="Off" />
          </div>
        </SpCard>

        <SpCard>
          <SpProgressBar value={0.6} label="60%" />
          <div style={{ marginBlockStart: 12 }}>
            <Sparkline points={[10, 30, 20, 55, 60, 80]} ariaLabel="Trend" />
          </div>
          <div style={{ marginBlockStart: 12 }}>
            <SpButton variant="secondary" onClick={() => setOpen(true)}>
              {t("styleGuide.openDialog")}
            </SpButton>
          </div>
        </SpCard>
      </div>

      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title={t("styleGuide.dialogTitle")}
        footer={<SpButton onClick={() => setOpen(false)}>{t("dialog.close")}</SpButton>}
      >
        <p>{t("styleGuide.dialogBody")}</p>
      </Modal>
    </main>
  );
}
