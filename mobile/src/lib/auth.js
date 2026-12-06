// Login state shared by every screen: the signed-in user, sign in / out, server address.
import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, DEFAULT_SERVER, setServer, setToken, setUnauthorizedHandler } from "./api";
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
      const s = (await getItem(K_SERVER)) || DEFAULT_SERVER;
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

  const changeServer = useCallback(async (url) => {
    setServer(url);
    setServerState(url.trim().replace(/\/+$/, ""));
    await setItem(K_SERVER, url.trim().replace(/\/+$/, ""));
  }, []);

  const refreshUser = useCallback(async () => { setUser(await api("/api/auth/me")); }, []);

  const value = useMemo(() => ({ ready, user, server, notice, setNotice, signIn, signOut, changeServer, refreshUser }),
    [ready, user, server, notice, signIn, signOut, changeServer, refreshUser]);
  return React.createElement(AuthContext.Provider, { value }, children);
}

export const useAuth = () => useContext(AuthContext);
