import { useTranslation } from "react-i18next";

import type { TeachingState } from "../shared/api";
import { CheckIcon, CircleIcon, StopIcon } from "../shared/icons";

/** Draft / Published / Hidden: an icon AND the word (never colour alone). */
export function StateTag({ state }: { state: TeachingState }) {
  const { t } = useTranslation();
  const Icon = state === "published" ? CheckIcon : state === "hidden" ? StopIcon : CircleIcon;
  return (
    <span className="state-tag">
      <Icon size={14} aria-hidden="true" />
      {t(`teaching.state.${state}`)}
    </span>
  );
}
