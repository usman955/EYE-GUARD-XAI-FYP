// Enter the 6-character email code (OTP). Patients are signed in; doctors then wait for approval.
import React, { useEffect, useRef, useState } from "react";
import { Text, TextInput } from "react-native";
import { router, useLocalSearchParams } from "expo-router";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { C } from "../../lib/theme";
import { Button, Card, ErrorText, P, Screen, s } from "../../components/ui";
import { Brand } from "../../components/brand";

export default function Verify() {
  const { email, message } = useLocalSearchParams();
  const { signIn } = useAuth();
  const [code, setCode] = useState("");
  const [info, setInfo] = useState(message || `Enter the 6-character code sent to ${email}.`);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [wait, setWait] = useState(60);
  const timer = useRef(null);

  useEffect(() => {
    timer.current = setInterval(() => setWait((w) => (w > 0 ? w - 1 : 0)), 1000);
    return () => clearInterval(timer.current);
  }, []);

  async function confirm() {
    setErr(""); setBusy(true);
    try {
      const j = await api("/api/auth/verify-email", { method: "POST", json: { email, code: code.trim() } });
      if (j.pending) router.replace({ pathname: "/pending", params: { message: j.message } });
      else { await signIn(j); router.replace("/home"); }
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  }

  async function resend() {
    setErr("");
    try {
      const j = await api("/api/auth/resend-code", { method: "POST", json: { email } });
      setInfo(j.message); setWait(60);
    } catch (e) {
      setErr(e.message);
      const m = /(\d+) seconds/.exec(e.message);
      if (m) setWait(Number(m[1]));
    }
  }

  return (
    <Screen edges={["top", "bottom"]}>
      <Brand subtitle="Confirm your email address." />
      <Card>
        <Text style={{ fontSize: 20, fontWeight: "800", color: C.ink }}>Check your email</Text>
        <P muted>{info}</P>
        <TextInput value={code} onChangeText={(v) => setCode(v.replace(/\s/g, "").slice(0, 6))} autoCapitalize="characters"
          autoCorrect={false} autoComplete="one-time-code" textContentType="oneTimeCode" placeholder="• • • • • •" maxLength={6}
          placeholderTextColor="#9CA3AF" accessibilityLabel="6-character code" onSubmitEditing={confirm}
          style={[s.input, { fontSize: 26, letterSpacing: 10, textAlign: "center", fontWeight: "700" }]} />
        <ErrorText>{err}</ErrorText>
        <Button title="Confirm email" onPress={confirm} loading={busy} disabled={code.length !== 6} />
        <Button title={wait > 0 ? `Send a new code (${wait}s)` : "Send a new code"} kind="quiet" onPress={resend} disabled={wait > 0} />
        <Button title="Back to sign in" kind="quiet" onPress={() => router.replace("/login")} />
        <P muted style={{ fontSize: 12 }}>The code expires after a few minutes. Check your spam folder if it doesn't arrive.</P>
      </Card>
    </Screen>
  );
}
