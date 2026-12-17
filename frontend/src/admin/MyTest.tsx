import { useTranslation } from "react-i18next";

import type { MyTest } from "../shared/api";
import { ProgressBadge } from "../shared/ProgressBadge";
import { SpButton } from "../shared/primitives";

/** Group 6a: one person's OWN tracked test of a course: status in words (the badge colour only repeats them), how many
 *  activities are done, minutes spent, and "Start my test again". Nothing about anybody else. */
export function MyTestLine({ test, title, onRestart, busy = false }: {
  test: MyTest | null | undefined;
  title: string;
  onRestart: () => void;
  busy?: boolean;
}) {
  const { t } = useTranslation();
  if (!test) return <small>{t("testLaunch.none")}</small>;
  return (
    <span style={{ display: "inline-flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
      <ProgressBadge status={test.status} />
      <small>
        {t("testLaunch.line", { done: test.aus_satisfied, total: test.aus_counted, minutes: Math.round(test.seconds_spent / 60) })}
      </small>
      <SpButton variant="tertiary" disabled={busy} onClick={onRestart} aria-label={t("testLaunch.restartNamed", { title })}>
        {t("testLaunch.restart")}
      </SpButton>
    </span>
  );
}
