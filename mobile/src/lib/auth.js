// Login state shared by every screen: the signed-in user, sign in / out, server address.
import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, DEFAULT_SERVER, DEV_SERVER, fixPort, getServer, ping, setServer, setToken, setUnauthorizedHandler } from "./api";
import { getItem, removeItem, setItem } from "./storage";

const AuthContext = createContext(null);
const K_TOKEN = "eg_token";
const K_SERVER = "eg_server";

export function AuthProvider({ children }) {
  const [ready, setReady] = useState(false);
  const [user, setUser] = useState(null);
  const [server, setServerState] = useState(DEFAULT_SERVER);
  const [notice, setNotice] = useState("");      // e.g. "Your session has expired"

  const signOut = useCallback(async (message = "") => {
    setToken(null);
    setUser(null);
    setNotice(message);
    await removeItem(K_TOKEN);
  }, []);

  // restore the saved server and session when the app starts
  useEffect(() => {
    setUnauthorizedHandler((msg) => { signOut(msg); });
    (async () => {
      let s = fixPort((await getItem(K_SERVER)) || DEFAULT_SERVER);
      // Saved address no longer answers (new Wi-Fi, old example address) but the laptop running
      // Expo does: switch to the laptop automatically.
      if (DEV_SERVER && s !== DEV_SERVER && !(await ping(s)) && (await ping(DEV_SERVER))) {
        s = DEV_SERVER;
        await setItem(K_SERVER, s);
      }
      setServer(s);
      setServerState(s);
      const t = await getItem(K_TOKEN);
      if (t) {
        setToken(t);
        try { setUser(await api("/api/auth/me", { timeout: 8000 })); }
        catch { setToken(null); }
      }
      setReady(true);
    })();
  }, [signOut]);

  // called with the {token, user} answer of login / verify-email
  const signIn = useCallback(async (session) => {
    setToken(session.token);
    await setItem(K_TOKEN, session.token);
    setNotice("");
    setUser(session.user);
  }, []);

  // A session belongs to one server: never send the token to a different address.
  const changeServer = useCallback(async (url) => {
    const next = fixPort(url.trim()).replace(/\/+$/, "");
    if (next !== getServer() && (await getItem(K_TOKEN))) await signOut("The server address changed. Sign in again.");
    setServer(next);
    setServerState(next);
    await setItem(K_SERVER, next);
  }, [signOut]);

  const refreshUser = useCallback(async () => { setUser(await api("/api/auth/me")); }, []);

  const value = useMemo(() => ({ ready, user, server, notice, setNotice, signIn, signOut, changeServer, refreshUser }),
    [ready, user, server, notice, signIn, signOut, changeServer, refreshUser]);
  return React.createElement(AuthContext.Provider, { value }, children);
}

export const useAuth = () => useContext(AuthContext);
