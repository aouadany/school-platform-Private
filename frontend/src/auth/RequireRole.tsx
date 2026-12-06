import { useTranslation } from "react-i18next";
import { Navigate, useLocation } from "react-router-dom";
import type { ReactNode } from "react";

import { useAuth } from "./AuthContext";
import { hasAnyRole } from "./roles";

/** Guard for a page. Not signed in -> the sign-in page. A person who must choose a new password is sent there before
 *  anything else. A wrong role gets the "not allowed" page (the server refuses the data anyway). Source idea:
 *  learnstick e820849e frontend/src/auth/RequireRole.tsx (rewritten). */
export function RequireRole({ roles, children }: { roles?: string[]; children: ReactNode }) {
  const { status, user } = useAuth();
  const { t } = useTranslation();
  const loc = useLocation();
  if (status === "loading") return <p role="status">{t("common.loading")}</p>;
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  if (user.must_change_password && loc.pathname !== "/change-password") {
    return <Navigate to="/change-password" replace />;
  }
  if (roles && !hasAnyRole(user, roles)) {
    return (
      <main style={{ padding: 24 }}>
        <h1>{t("auth.notAllowed.title")}</h1>
        <p>{t("auth.notAllowed.body")}</p>
      </main>
    );
  }
  return <>{children}</>;
}
