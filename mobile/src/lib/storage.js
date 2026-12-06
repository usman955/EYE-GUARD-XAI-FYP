// Small key-value storage: SecureStore (encrypted) on phones, localStorage in a web browser.
import { Platform } from "react-native";
import * as SecureStore from "expo-secure-store";

const web = Platform.OS === "web";

export async function getItem(key) {
  try {
    if (web) return globalThis.localStorage ? globalThis.localStorage.getItem(key) : null;
    return await SecureStore.getItemAsync(key);
  } catch {
    return null;
  }
}

export async function setItem(key, value) {
  try {
    if (web) { if (globalThis.localStorage) globalThis.localStorage.setItem(key, value); return; }
    await SecureStore.setItemAsync(key, value);
  } catch {
    /* storage unavailable: the app still works for this session */
  }
}

export async function removeItem(key) {
  try {
    if (web) { if (globalThis.localStorage) globalThis.localStorage.removeItem(key); return; }
    await SecureStore.deleteItemAsync(key);
  } catch {
    /* ignore */
  }
}
