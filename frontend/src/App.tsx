import { useTranslation } from "react-i18next";
import { Link, Navigate, Outlet, Route, Routes, useNavigate } from "react-router-dom";

import { ChangePasswordPage } from "./account/ChangePasswordPage";
import { MyAccountPage } from "./account/MyAccountPage";
import { UsersPage } from "./admin/UsersPage";
import { useAuth } from "./auth/AuthContext";
import { LoginPage } from "./auth/LoginPage";
import { RequireRole } from "./auth/RequireRole";
import { roleKeys } from "./auth/roles";
import { LanguageSwitcher } from "./shared/LanguageSwitcher";
import { StyleGuide } from "./shared/primitives/StyleGuide";
import { SpButton } from "./shared/primitives";
import { ThemeSwitcher } from "./shared/ThemeSwitcher";

/** The app chrome for a signed-in person: brand, name, account link, language, theme, sign out. */
function Shell() {
  const { t } = useTranslation();
  const { user, signOut } = useAuth();
  const nav = useNavigate();
  return (
    <>
      <header style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center", justifyContent: "space-between", padding: "12px 24px" }}>
        <nav aria-label={t("nav.main")} style={{ display: "flex", gap: 16, alignItems: "center" }}>
          <Link to="/"><strong>{t("brand")}</strong></Link>
          {user?.role === "owner" && <Link to="/admin/users">{t("admin.users.title")}</Link>}
        </nav>
        <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <Link to="/account">{user?.display_name}</Link>
          <LanguageSwitcher arabic />
          <ThemeSwitcher />
          <SpButton variant="secondary" onClick={() => signOut().then(() => nav("/login", { replace: true }))}>
            {t("auth.signOut")}
          </SpButton>
        </div>
      </header>
      <Outlet />
    </>
  );
}

/** Where each role lands. Real screens arrive with their phases; today it is a welcome. */
function Home() {
  const { t } = useTranslation();
  const { user } = useAuth();
  return (
    <main style={{ padding: 24, maxInlineSize: 800, marginInline: "auto" }}>
      <h1>{t("home.welcome", { name: user?.first_name ?? user?.display_name })}</h1>
      <p>{t("home.role", { role: user ? roleKeys(user).map((k) => t(k)).join(", ") : "" })}</p>
      <p>{t("home.soon")}</p>
    </main>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/design-system" element={<StyleGuide />} />
      <Route
        element={
          <RequireRole>
            <Shell />
          </RequireRole>
        }
      >
        <Route index element={<Home />} />
        <Route path="/account" element={<MyAccountPage />} />
        <Route path="/change-password" element={<ChangePasswordPage />} />
        <Route
          path="/admin/users"
          element={
            <RequireRole roles={["owner"]}>
              <UsersPage />
            </RequireRole>
          }
        />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
