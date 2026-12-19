import { useEffect } from "react";
import { useTranslation } from "react-i18next";

import { api } from "./shared/api";
import { rememberLanguage } from "./shared/language";
import { Link, Navigate, Outlet, Route, Routes, useNavigate } from "react-router-dom";

import { ChangePasswordPage } from "./account/ChangePasswordPage";
import { MyAccountPage } from "./account/MyAccountPage";
import { ClassPage } from "./admin/ClassPage";
import { ClassesPage } from "./admin/ClassesPage";
import { ContentPage } from "./admin/ContentPage";
import { CoursePage } from "./admin/CoursePage";
import { ImportPage } from "./admin/ImportPage";
import { LicencesPage } from "./admin/LicencesPage";
import { MyTeachersPage } from "./admin/MyTeachersPage";
import { OurContentPage } from "./admin/OurContentPage";
import { SchoolSettingsPage } from "./admin/SchoolSettingsPage";
import { SchoolsPage } from "./admin/SchoolsPage";
import { PeoplePage } from "./admin/UsersPage";
import { useAuth } from "./auth/AuthContext";
import { LoginPage } from "./auth/LoginPage";
import { RequireRole } from "./auth/RequireRole";
import { roleKeys } from "./auth/roles";
import { JoinClassPage } from "./student/JoinClassPage";
import { MyClassesPage } from "./student/MyClassesPage";
import { MyCoursesPage } from "./student/MyCoursesPage";
import { MyTeachingCoursePage } from "./student/MyTeachingCoursePage";
import { ClassProgressPage } from "./admin/ClassProgressPage";
import { SchoolProvider, useSchool } from "./schools/SchoolContext";
import { SchoolScoped } from "./schools/SchoolScoped";
import { CourseBuilderPage } from "./teaching/CourseBuilderPage";
import { ProgressGridPage } from "./teaching/ProgressGridPage";
import { CoursesPage } from "./teaching/CoursesPage";
import { PageEditorPage } from "./teaching/PageEditorPage";
import { SchoolSwitcher } from "./schools/SchoolSwitcher";
import { ARABIC_ENABLED } from "./shared/features";
import { LanguageSwitcher } from "./shared/LanguageSwitcher";
import { StyleGuide } from "./shared/primitives/StyleGuide";
import { SpButton } from "./shared/primitives";
import { ThemeSwitcher } from "./shared/ThemeSwitcher";

/** The interface language of a signed-in person.
 *  - Arabic is offered when the master switch is on AND (the owner, who reviews it, or the selected school turned it on).
 *  - The language saved on the account is applied at sign-in and on every reload (and remembered on this device).
 *  - Choosing a language in the header saves it on the account.
 *  - If Arabic is not offered (a school turned it off, or the person switched to a school without it), a person who
 *    chose Arabic sees English; the saved choice stays, so Arabic returns where it is offered again. */
function HeaderLanguage() {
  const { i18n } = useTranslation();
  const { user, setUser } = useAuth();
  const { current, ready } = useSchool();
  const allowed = ARABIC_ENABLED && (user?.role === "owner" || Boolean(current?.arabic_enabled));
  const saved = user?.language ?? null;
  const userId = user?.id;
  useEffect(() => {
    if (!userId) return;
    const apply = (code: string, remember: boolean) => {
      if (i18n.language !== code) void i18n.changeLanguage(code);
      if (remember) rememberLanguage(code);
    };
    if (saved === "en" || saved === "fr") {
      apply(saved, true);
      return;
    }
    if (!ready) return; // whether Arabic is offered is known only once the schools are read
    if (saved === "ar") apply(allowed ? "ar" : "en", allowed);
    else if (i18n.language.startsWith("ar") && !allowed) apply("en", false);
  }, [userId, saved, allowed, ready, i18n]);

  function chosen(code: string) {
    api.setLanguage(code).then((me) => user && setUser({ ...user, language: me.language ?? code })).catch(() => {
      /* not saved (offline, or Arabic not offered): this page keeps the choice, the account keeps the old one */
    });
  }
  return <LanguageSwitcher arabic arabicEnabled={allowed} onChoose={chosen} />;
}

/** The app chrome for a signed-in person: brand (the school's name when one is selected), nav, school switcher,
 *  account link, language, theme, sign out. */
function Shell() {
  const { t } = useTranslation();
  const { user, signOut } = useAuth();
  const { current, myRoles, logoUrl } = useSchool();
  const nav = useNavigate();
  const owner = user?.role === "owner";
  const admin = (owner && current !== null) || myRoles.includes("school_admin");
  const people = owner || myRoles.includes("school_admin"); // a coordinator has no People page, only My teachers
  const coordinator = !owner && myRoles.includes("coordinator");
  const classesNav = admin || myRoles.includes("teacher") || coordinator;
  const studentNav = !owner && myRoles.includes("student") && !classesNav;
  const myCourses = !owner && myRoles.includes("student"); // group 6b: every student, also one who teaches elsewhere
  const ourContent = admin || myRoles.includes("teacher"); // group 5b: school admins and teachers (the owner with a school chosen)
  return (
    <>
      <header style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center", justifyContent: "space-between", padding: "12px 24px" }}>
        <nav aria-label={t("nav.main")} style={{ display: "flex", gap: 16, alignItems: "center", flexWrap: "wrap" }}>
          <Link to="/" style={{ display: "flex", gap: 8, alignItems: "center" }}>
            {logoUrl && <img src={logoUrl} alt="" style={{ blockSize: 32, maxInlineSize: 120, objectFit: "contain" }} />}
            <strong>{current?.name ?? t("brand")}</strong>
          </Link>
          {owner && <Link to="/admin/schools">{t("admin.schools.title")}</Link>}
          {owner && <Link to="/admin/content">{t("nav.content")}</Link>}
          {people && <Link to="/people">{t("admin.users.title")}</Link>}
          {coordinator && <Link to="/my-teachers">{t("nav.myTeachers")}</Link>}
          {classesNav && <Link to="/classes">{t("nav.classes")}</Link>}
          {classesNav && <Link to="/courses">{t("nav.teachingCourses")}</Link>}
          {ourContent && <Link to="/our-content">{t("nav.ourContent")}</Link>}
          {admin && <Link to="/import">{t("nav.import")}</Link>}
          {myCourses && <Link to="/my-courses">{t("nav.myCourses")}</Link>}
          {studentNav && <Link to="/my-classes">{t("nav.myClasses")}</Link>}
          {studentNav && <Link to="/join">{t("nav.join")}</Link>}
          {admin && <Link to="/school/settings">{t("admin.school.title")}</Link>}
        </nav>
        <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <SchoolSwitcher />
          <Link to="/account">{user?.display_name}</Link>
          <HeaderLanguage />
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
    <SchoolProvider>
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
            path="/admin/schools"
            element={
              <RequireRole roles={["owner"]}>
                <SchoolsPage />
              </RequireRole>
            }
          />
          <Route
            path="/admin/content"
            element={
              <RequireRole roles={["owner"]}>
                <ContentPage />
              </RequireRole>
            }
          />
          <Route
            path="/admin/content/:id"
            element={
              <RequireRole roles={["owner"]}>
                <CoursePage />
              </RequireRole>
            }
          />
          <Route
            path="/our-content"
            element={
              <RequireRole roles={["owner", "school_admin", "teacher"]} inSchool={["school_admin", "teacher"]}>
                <SchoolScoped><OurContentPage /></SchoolScoped>
              </RequireRole>
            }
          />
          <Route
            path="/our-content/:courseId/licences"
            element={
              <RequireRole roles={["school_admin"]} inSchool={["school_admin"]}>
                <SchoolScoped><LicencesPage /></SchoolScoped>
              </RequireRole>
            }
          />
          <Route
            path="/people"
            element={
              <RequireRole roles={["owner", "school_admin"]} inSchool={["school_admin"]}>
                <SchoolScoped><PeoplePage /></SchoolScoped>
              </RequireRole>
            }
          />
          <Route
            path="/import"
            element={
              <RequireRole roles={["owner", "school_admin"]} inSchool={["school_admin"]}>
                <SchoolScoped><ImportPage /></SchoolScoped>
              </RequireRole>
            }
          />
          <Route
            path="/my-teachers"
            element={
              <RequireRole roles={["coordinator"]} inSchool={["coordinator"]}>
                <SchoolScoped><MyTeachersPage /></SchoolScoped>
              </RequireRole>
            }
          />
          <Route
            path="/classes"
            element={
              <RequireRole roles={["owner", "school_admin", "teacher", "coordinator"]} inSchool={["school_admin", "teacher", "coordinator"]}>
                <SchoolScoped><ClassesPage /></SchoolScoped>
              </RequireRole>
            }
          />
          <Route
            path="/classes/:id/progress"
            element={
              <RequireRole roles={["owner", "school_admin", "teacher", "coordinator"]} inSchool={["school_admin", "teacher", "coordinator"]}>
                <SchoolScoped><ClassProgressPage /></SchoolScoped>
              </RequireRole>
            }
          />
          <Route
            path="/classes/:id"
            element={
              <RequireRole roles={["owner", "school_admin", "teacher", "coordinator", "student"]} inSchool={["school_admin", "teacher", "coordinator", "student"]}>
                <SchoolScoped><ClassPage /></SchoolScoped>
              </RequireRole>
            }
          />
          <Route
            path="/my-classes"
            element={
              <RequireRole roles={["student"]} inSchool={["student"]}>
                <SchoolScoped><MyClassesPage /></SchoolScoped>
              </RequireRole>
            }
          />
          <Route
            path="/my-courses"
            element={
              <RequireRole roles={["student"]} inSchool={["student"]}>
                <SchoolScoped><MyCoursesPage /></SchoolScoped>
              </RequireRole>
            }
          />
          <Route
            path="/my-courses/t/:id"
            element={
              <RequireRole roles={["student"]} inSchool={["student"]}>
                <SchoolScoped><MyTeachingCoursePage /></SchoolScoped>
              </RequireRole>
            }
          />
          <Route
            path="/join"
            element={
              <RequireRole roles={["student"]}>
                <JoinClassPage />
              </RequireRole>
            }
          />
          <Route
            path="/school/settings"
            element={
              <RequireRole roles={["owner", "school_admin"]} inSchool={["school_admin"]}>
                <SchoolScoped><SchoolSettingsPage /></SchoolScoped>
              </RequireRole>
            }
          />
          <Route
            path="/courses"
            element={
              <RequireRole roles={["owner", "school_admin", "teacher", "coordinator"]} inSchool={["school_admin", "teacher", "coordinator"]}>
                <SchoolScoped><CoursesPage /></SchoolScoped>
              </RequireRole>
            }
          />
          <Route
            path="/courses/:id"
            element={
              <RequireRole roles={["owner", "school_admin", "teacher", "coordinator"]} inSchool={["school_admin", "teacher", "coordinator"]}>
                <SchoolScoped><CourseBuilderPage /></SchoolScoped>
              </RequireRole>
            }
          />
          <Route
            path="/courses/:id/progress"
            element={
              <RequireRole roles={["owner", "school_admin", "teacher", "coordinator"]} inSchool={["school_admin", "teacher", "coordinator"]}>
                <SchoolScoped><ProgressGridPage /></SchoolScoped>
              </RequireRole>
            }
          />
          <Route
            path="/courses/:id/pages/:itemId"
            element={
              <RequireRole roles={["owner", "school_admin", "teacher", "coordinator"]} inSchool={["school_admin", "teacher", "coordinator"]}>
                <SchoolScoped><PageEditorPage /></SchoolScoped>
              </RequireRole>
            }
          />
          <Route path="/admin/users" element={<Navigate to="/people" replace />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </SchoolProvider>
  );
}
