// Where the app finds the EyeGuard backend. On a phone: the laptop's Wi-Fi address + :8000.
import React, { useState } from "react";
import { router } from "expo-router";
import { DEV_SERVER, fixPort, isPrivateHost, isSecureAddress, ping } from "../lib/api";
import { useAuth } from "../lib/auth";
import { Button, Card, ErrorText, Field, H, Notice, P, Screen } from "../components/ui";

export default function Server() {
  const { server, changeServer } = useAuth();
  const [url, setUrl] = useState(server);
  const [state, setState] = useState(null);   // null | "ok" | "fail" | "insecure"
  const [busy, setBusy] = useState(false);

  // No scheme typed: a Wi-Fi address (192.168…) gets http://, an internet address gets https://
  const clean = () => {
    let u = url.trim();
    if (u && !/^https?:\/\//i.test(u)) u = (isPrivateHost("http://" + u) ? "http://" : "https://") + u;
    return fixPort(u).replace(/\/+$/, "");
  };

  async function test() {
    const u = clean(); setUrl(u);
    if (!isSecureAddress(u)) { setState("insecure"); return false; }
    setBusy(true); setState(null);
    const h = await ping(u);
    setState(h ? "ok" : "fail"); setBusy(false);
    return !!h;
  }
  async function save() {
    const u = clean(); setUrl(u);
    if (!isSecureAddress(u)) { setState("insecure"); return; }
    await changeServer(u);
    router.back();
  }

  return (
    <Screen>
      <Card>
        <H>Server address</H>
        <Field value={url} onChangeText={setUrl} autoCapitalize="none" autoCorrect={false} keyboardType="url"
          placeholder="http://192.168.1.5:8000" />
        {state === "ok" ? <Notice tone="teal" icon="checkmark-circle-outline">Connected. The EyeGuard server is running.</Notice> : null}
        <ErrorText>{state === "fail" ? "No answer from this address. Check that the server window on the laptop is open, that both devices use the same Wi-Fi, and open the address followed by /api/health in the phone's browser to test. On university Wi-Fi, use your phone's hotspot."
          : state === "insecure" ? "Internet addresses must start with https:// so your data is encrypted. On Wi-Fi, use the laptop address such as http://192.168.1.7:8000." : ""}</ErrorText>
        {DEV_SERVER && url !== DEV_SERVER ? (
          <Button title={`Use this laptop (${DEV_SERVER})`} kind="quiet" icon="laptop-outline" onPress={() => { setUrl(DEV_SERVER); setState(null); }} />
        ) : null}
        <Button title="Test connection" kind="quiet" icon="pulse-outline" onPress={test} loading={busy} />
        <Button title="Save" onPress={save} />
      </Card>
      <Card>
        <H>How to find the address</H>
        <P>1. On the laptop, double-click start_all.bat. It starts the EyeGuard server and Expo together.</P>
        <P>2. When the app is opened from Expo Go on the same Wi-Fi, it finds the laptop automatically. Otherwise tap "Use this laptop", or enter the "Phone" address shown in the server window, e.g. http://192.168.1.7:8000.</P>
        <P muted>Phone and laptop must be on the same Wi-Fi. University and public Wi-Fi often block phones from reaching a laptop; then connect the laptop to your phone's hotspot. To check the connection, open the address followed by /api/health in the phone's browser.</P>
      </Card>
    </Screen>
  );
}
