// Account: profile, preferred language, server address, sign out.
import React, { useState } from "react";
import { Text, View } from "react-native";
import { router } from "expo-router";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { C } from "../../lib/theme";
import { Button, Card, ErrorText, H, Notice, P, Screen, Segmented } from "../../components/ui";

const ROLE = { admin: "Administrator", doctor: "Doctor", user: "Patient" };

export default function Account() {
  const { user, server, signOut, refreshUser } = useAuth();
  const [err, setErr] = useState("");
  const [saved, setSaved] = useState(false);
  if (!user) return null;

  async function setLang(language) {
    setErr(""); setSaved(false);
    try { await api("/api/auth/me", { method: "PATCH", json: { language } }); await refreshUser(); setSaved(true); }
    catch (e) { setErr(e.message); }
  }

  return (
    <Screen>
      <Card>
        <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
          <View style={{ width: 52, height: 52, borderRadius: 26, backgroundColor: C.navy, alignItems: "center", justifyContent: "center" }}>
            <Text style={{ color: "#fff", fontSize: 20, fontWeight: "800" }}>{user.name.replace(/^dr\.?\s+/i, "")[0]?.toUpperCase()}</Text>
          </View>
          <View style={{ flex: 1 }}>
            <Text style={{ fontSize: 18, fontWeight: "800", color: C.ink }}>{user.name}</Text>
            <P muted>{user.email}</P>
            <P style={{ color: C.teal, fontWeight: "700" }}>{ROLE[user.role] || user.role}</P>
          </View>
        </View>
        {user.role === "doctor" ? (
          <P muted>{[user.pmdc_number && `${user.licence_authority || "Licence"} ${user.pmdc_number}`, user.institution, user.specialty].filter(Boolean).join(" · ")}</P>
        ) : null}
      </Card>
      <Card>
        <H>Language for explanations</H>
        <Segmented options={[["en", "English"], ["ur", "اردو"]]} value={user.language || "en"} onChange={setLang} />
        {saved ? <Notice tone="teal" icon="checkmark-circle-outline">Saved.</Notice> : null}
        <ErrorText>{err}</ErrorText>
      </Card>
      <Card>
        <H>Server</H>
        <P muted>{server}</P>
        <Button title="Change server address" kind="quiet" icon="server-outline" onPress={() => router.push("/server")} />
      </Card>
      <Button title="Sign out" kind="danger" icon="log-out-outline" onPress={async () => { await signOut(""); router.replace("/login"); }} />
      <Button title="Sign out on all devices" kind="quiet" icon="phone-portrait-outline" onPress={async () => {
        setErr("");
        try { await api("/api/auth/logout-all", { method: "POST" }); await signOut("You have been signed out on all devices."); router.replace("/login"); }
        catch (e) { setErr(e.message); }
      }} />
      <P muted style={{ textAlign: "center", fontSize: 12 }}>EyeGuard-XAI · research prototype · not a medical diagnosis</P>
    </Screen>
  );
}
