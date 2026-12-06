// Where the app finds the EyeGuard backend. On a phone: the laptop's Wi-Fi address + :8000.
import React, { useState } from "react";
import { router } from "expo-router";
import { ping } from "../lib/api";
import { useAuth } from "../lib/auth";
import { Button, Card, ErrorText, Field, H, Notice, P, Screen } from "../components/ui";

export default function Server() {
  const { server, changeServer } = useAuth();
  const [url, setUrl] = useState(server);
  const [state, setState] = useState(null);   // null | "ok" | "fail"
  const [busy, setBusy] = useState(false);

  const clean = () => { let u = url.trim(); if (u && !/^https?:\/\//.test(u)) u = "http://" + u; return u.replace(/\/+$/, ""); };

  async function test() {
    setBusy(true); setState(null);
    const h = await ping(clean());
    setState(h ? "ok" : "fail"); setBusy(false);
    return !!h;
  }
  async function save() {
    const u = clean(); setUrl(u);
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
        <ErrorText>{state === "fail" ? "No answer from this address. Check the address, that the server is running, and that both devices use the same Wi-Fi." : ""}</ErrorText>
        <Button title="Test connection" kind="quiet" icon="pulse-outline" onPress={test} loading={busy} />
        <Button title="Save" onPress={save} />
      </Card>
      <Card>
        <H>How to find the address</H>
        <P>1. On the laptop, start the server with <P style={{ fontWeight: "700" }}>--host 0.0.0.0</P> so phones can reach it.</P>
        <P>2. In Command Prompt run <P style={{ fontWeight: "700" }}>ipconfig</P> and find "IPv4 Address" under your Wi-Fi adapter, e.g. 192.168.1.5.</P>
        <P>3. Enter it here as http://192.168.1.5:8000</P>
        <P muted>Phone and laptop must be on the same Wi-Fi network.</P>
      </Card>
    </Screen>
  );
}
