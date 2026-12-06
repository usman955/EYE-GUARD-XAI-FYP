// Sign in. An unconfirmed email goes to the code screen; a pending doctor sees the reason.
import React, { useState } from "react";
import { KeyboardAvoidingView, Platform, Text } from "react-native";
import { router } from "expo-router";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { C } from "../../lib/theme";
import { Button, Card, ErrorText, Field, Notice, Screen, s } from "../../components/ui";
import { Brand, ServerChip } from "../../components/brand";

export default function Login() {
  const { signIn, notice } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function submit() {
    setErr(""); setBusy(true);
    try {
      const j = await api("/api/auth/login", { method: "POST", json: { email: email.trim(), password } });
      await signIn(j);
      router.replace("/home");
    } catch (e) {
      if (e.data && e.data.code === "email_unverified") {
        router.push({ pathname: "/verify", params: { email: e.data.email, message: e.data.message } });
      } else setErr(e.message);
    } finally { setBusy(false); }
  }

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <Screen edges={["top", "bottom"]}>
        <Brand subtitle="Early signs of eye disease, clearly explained." />
        {notice ? <Notice tone="amber">{notice}</Notice> : null}
        <Card>
          <Text style={{ fontSize: 20, fontWeight: "800", color: C.ink }}>Sign in</Text>
          <Field label="Email" value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address"
            autoComplete="email" textContentType="emailAddress" placeholder="you@example.com" />
          <Field label="Password" value={password} onChangeText={setPassword} secureTextEntry autoComplete="password"
            textContentType="password" placeholder="Your password" onSubmitEditing={submit} />
          <ErrorText>{err}</ErrorText>
          <Button title="Sign in" onPress={submit} loading={busy} disabled={!email || !password} />
          <Button title="Create an account" kind="quiet" onPress={() => router.push("/register")} />
        </Card>
        <ServerChip />
        <Text style={[s.hint, { textAlign: "center" }]}>A screening aid, not a diagnosis.</Text>
      </Screen>
    </KeyboardAvoidingView>
  );
}
