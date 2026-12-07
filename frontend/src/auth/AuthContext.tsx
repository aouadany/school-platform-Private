import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { api, refreshSession, type Me } from "../shared/api";
import i18n from "../shared/i18n";
import { rememberLanguage } from "../shared/language";

/** The language saved on the account is applied the moment the account is read, BEFORE any screen is drawn (a screen that
 *  mounts and only then sees the language change can miss the change). English and French are applied here; Arabic needs
 *  to know whether the school offers it, so App's HeaderLanguage decides that once the schools are read. */
async function applySavedLanguage(me: Me): Promise<void> {
  if (me.language === "en" || me.language === "fr") {
    if (i18n.language !== me.language) await i18n.changeLanguage(me.language);
    rememberLanguage(me.language);
  }
}

/** Auth state. The access token is in memory only; persistence is the HttpOnly refresh cookie. On load the app asks the
 *  server for a session (refresh), and while signed in it keeps the access token fresh. Source idea: learnstick e820849e
 *  frontend/src/auth/AuthContext.tsx (rewritten). */
type Status = "loading" | "anonymous" | "signedIn";

interface AuthValue {
  status: Status;
  user: Me | null;
  signIn: (ident: string, password: string, rememberMe: boolean) => Promise<Me>;
  signOut: () => Promise<void>;
  reload: () => Promise<void>;
  setUser: (u: Me) => void;
}

const Ctx = createContext<AuthValue | null>(null);

// The access token lives 15 minutes; refresh well before that while the page is open.
export const KEEP_ALIVE_MS = 10 * 60 * 1000;

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [user, setUser] = useState<Me | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        if (await refreshSession()) {
          const me = await api.me();
          if (!cancelled) await applySavedLanguage(me);
          if (!cancelled) {
            setUser(me);
            setStatus("signedIn");
          }
          return;
        }
      } catch {
        /* no usable session */
      }
      if (!cancelled) setStatus("anonymous");
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (status !== "signedIn") return;
    const id = window.setInterval(() => {
      void refreshSession().then((ok) => {
        if (!ok) {
          setUser(null);
          setStatus("anonymous");
        }
      });
    }, KEEP_ALIVE_MS);
    return () => window.clearInterval(id);
  }, [status]);

  const signIn = useCallback(async (ident: string, password: string, rememberMe: boolean) => {
    await api.login(ident, password, rememberMe);
    const me = await api.me();
    await applySavedLanguage(me);
    setUser(me);
    setStatus("signedIn");
    return me;
  }, []);

  const signOut = useCallback(async () => {
    try {
      await api.logout();
    } finally {
      setUser(null);
      setStatus("anonymous");
    }
  }, []);

  const reload = useCallback(async () => {
    setUser(await api.me());
  }, []);

  const value = useMemo(
    () => ({ status, user, signIn, signOut, reload, setUser }),
    [status, user, signIn, signOut, reload],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthValue {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth must be used inside AuthProvider");
  return v;
}
