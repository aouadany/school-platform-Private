import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { useAuth } from "../auth/AuthContext";
import { api, type SchoolRow } from "../shared/api";
import { useTheme } from "../shared/theme";
import { applyAccent, applyTabIdentity } from "../shared/branding";

/** The schools the signed-in person can act in, and the one selected in the header switcher. Everything school-scoped
 *  (People, School settings) uses `current`. A person with ONE school never sees a switcher. The owner can also pick
 *  "All people" (current = null, allPeople = true). The choice is remembered in this browser only. */
const KEY = "sp-school";
export const ALL = "all";

interface Value {
  schools: SchoolRow[];
  /** Blob URL of the current school logo, or null. */
  logoUrl: string | null;
  current: SchoolRow | null;
  allPeople: boolean;
  /** My roles in the current school ("school_admin" for the owner). */
  myRoles: string[];
  select: (id: string) => void;
  reload: () => Promise<void>;
  /** Show a switcher? More than one school, or the owner (who also has All people). */
  showSwitcher: boolean;
}

const Ctx = createContext<Value | null>(null);

function stored(): string | null {
  try {
    return window.localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

export function SchoolProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const isOwner = user?.role === "owner";
  const [schools, setSchools] = useState<SchoolRow[]>([]);
  const [choice, setChoice] = useState<string | null>(stored);
  const [theme] = useTheme();

  const reload = useCallback(async () => {
    if (!user) {
      setSchools([]);
      return;
    }
    setSchools(isOwner ? await api.schools.listAll().catch(() => []) : user.schools);
  }, [user, isOwner]);
  useEffect(() => {
    void reload();
  }, [reload]);

  const allPeople = isOwner && choice === ALL;
  const current = allPeople ? null : (schools.find((s) => s.id === choice) ?? schools[0] ?? null);

  const select = useCallback((id: string) => {
    setChoice(id);
    try {
      window.localStorage.setItem(KEY, id);
    } catch {
      /* storage blocked: the choice holds for this page */
    }
  }, []);

  // Branding of the selected school: accent colour (readable by construction), tab title and icon.
  const brand = current?.brand_color ?? null;
  const hasFavicon = current?.assets.includes("favicon") ?? false;
  const currentId = current?.id;
  useEffect(() => {
    applyAccent(brand, theme);
  }, [brand, theme]);
  useEffect(() => {
    let url: string | null = null;
    let cancelled = false;
    (async () => {
      if (currentId && hasFavicon) {
        try {
          url = await api.schools.assetUrl(currentId, "favicon");
        } catch {
          url = null;
        }
      }
      if (!cancelled) applyTabIdentity(current?.name ?? document.title, url);
    })();
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- re-run only when the school or its favicon changes
  }, [currentId, hasFavicon, current?.name]);

  // The logo for the header (fetched with the token, shown from a local blob URL).
  const hasLogo = current?.assets.includes("logo") ?? false;
  const [logoUrl, setLogoUrl] = useState<string | null>(null);
  useEffect(() => {
    let made: string | null = null;
    let cancelled = false;
    if (currentId && hasLogo) {
      api.schools.assetUrl(currentId, "logo").then((u) => {
        made = u;
        if (cancelled) URL.revokeObjectURL(u);
        else setLogoUrl(u);
      }).catch(() => setLogoUrl(null));
    } else {
      setLogoUrl(null);
    }
    return () => {
      cancelled = true;
      if (made) URL.revokeObjectURL(made);
    };
  }, [currentId, hasLogo, schools]);

  const value = useMemo<Value>(
    () => ({
      logoUrl,
      schools,
      current,
      allPeople,
      myRoles: current?.my_roles ?? [],
      select,
      reload,
      showSwitcher: schools.length > 1 || (isOwner && schools.length > 0),
    }),
    [logoUrl, schools, current, allPeople, select, reload, isOwner],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSchool(): Value {
  const v = useContext(Ctx);
  if (!v) throw new Error("useSchool must be used inside SchoolProvider");
  return v;
}
