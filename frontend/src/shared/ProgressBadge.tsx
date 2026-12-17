import { useTranslation } from "react-i18next";

import type { ProgressStatus } from "./api";
import { CheckIcon, CircleIcon, ClockIcon, CloseIcon } from "./icons";
import { SpBadge, type SpBadgeTone } from "./primitives";

const TONE: Record<ProgressStatus, SpBadgeTone> = {
  not_started: "neutral", in_progress: "info", completed: "success", passed: "success", failed: "danger",
};
const ICON = { not_started: CircleIcon, in_progress: ClockIcon, completed: CheckIcon, passed: CheckIcon, failed: CloseIcon };

/** A progress status in words with an icon; the colour only repeats them (WCAG: never colour alone). */
export function ProgressBadge({ status }: { status: ProgressStatus }) {
  const { t } = useTranslation();
  const Icon = ICON[status] ?? CircleIcon; // an unknown status still renders (words from the server)
  return (
    <SpBadge tone={TONE[status] ?? "neutral"}>
      <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
        <Icon size={14} />
        {t(`testLaunch.status.${status}`)}
      </span>
    </SpBadge>
  );
}
