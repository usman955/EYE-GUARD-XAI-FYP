// Create an account: patients get access after confirming their email;
// doctors also give their licence details and wait for the administrator.
import React, { useState } from "react";
import { KeyboardAvoidingView, Platform, Text } from "react-native";
import { router } from "expo-router";
import { api } from "../../lib/api";
import { C } from "../../lib/theme";
import { Button, Card, ErrorText, Field, Notice, P, Screen, Segmented } from "../../components/ui";
import { Brand, ServerChip } from "../../components/brand";

export default function Register() {
  const [kind, setKind] = useState("patient");
  const [f, setF] = useState({ name: "", email: "", password: "", pmdc_number: "", licence_authority: "PMDC (Pakistan)", institution: "", specialty: "" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const set = (k) => (v) => setF((o) => ({ ...o, [k]: v }));

  async function submit() {
    setErr(""); setBusy(true);
    try {
      const body = { name: f.name.trim(), email: f.email.trim(), password: f.password, account_type: kind };
      if (kind === "doctor") Object.assign(body, {
        pmdc_number: f.pmdc_number.trim(), licence_authority: f.licence_authority.trim(),
        institution: f.institution.trim(), specialty: f.specialty.trim() || null,
      });
      const j = await api("/api/auth/register", { method: "POST", json: body });
      if (j.verify) router.replace({ pathname: "/verify", params: { email: j.email, message: j.message } });
      else if (j.pending) router.replace({ pathname: "/pending", params: { message: j.message } });
      else router.replace("/login");
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  }

  const ready = f.name && f.email && f.password && (kind === "patient" || (f.pmdc_number && f.licence_authority && f.institution));
  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <Screen edges={["top", "bottom"]}>
        <Brand subtitle="Create your account. Patients get simple results; doctors get full clinical detail." />
        <Card>
          <Text style={{ fontSize: 20, fontWeight: "800", color: C.ink }}>Create an account</Text>
          <Segmented options={[["patient", "I'm a patient"], ["doctor", "I'm a doctor"]]} value={kind} onChange={setKind} />
          <Field label="Full name" value={f.name} onChangeText={set("name")} autoComplete="name" placeholder="Your name" />
          <Field label="Email" value={f.email} onChangeText={set("email")} autoCapitalize="none" keyboardType="email-address" placeholder="you@example.com" />
          <Field label="Password" value={f.password} onChangeText={set("password")} secureTextEntry hint="At least 8 characters, with a letter and a number." />
          {kind === "doctor" ? (
            <>
              <Notice tone="navy">An administrator checks your licence with the issuing authority before you can sign in.</Notice>
              <Field label="Medical licence / registration number" value={f.pmdc_number} onChangeText={set("pmdc_number")} autoCapitalize="characters" placeholder="e.g. 12345-P" />
              <Field label="Issuing authority" value={f.licence_authority} onChangeText={set("licence_authority")} />
              <Field label="Hospital or clinic" value={f.institution} onChangeText={set("institution")} />
              <Field label="Specialty (optional)" value={f.specialty} onChangeText={set("specialty")} placeholder="e.g. Ophthalmology" />
            </>
          ) : null}
          <ErrorText>{err}</ErrorText>
          <Button title="Create account" onPress={submit} loading={busy} disabled={!ready} />
          <Button title="I already have an account" kind="quiet" onPress={() => router.replace("/login")} />
          <P muted style={{ fontSize: 12 }}>We'll email you a 6-character code to confirm your address.</P>
        </Card>
        <ServerChip />
      </Screen>
    </KeyboardAvoidingView>
  );
}
