// Home: greeting, quick numbers, scans that need review (doctors) and recent scans.
import React, { useCallback, useState } from "react";
import { RefreshControl, Text, View } from "react-native";
import { router, useFocusEffect } from "expo-router";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { C } from "../../lib/theme";
import { Button, Card, Empty, ErrorText, H, Notice, P, ScanRow, Screen } from "../../components/ui";

function Stat({ value, label, tone = C.navy }) {
  return (
    <View style={{ flex: 1, backgroundColor: "#fff", borderRadius: 12, borderWidth: 1, borderColor: C.line, padding: 12, gap: 2 }}>
      <Text style={{ fontSize: 24, fontWeight: "800", color: tone }}>{value ?? "–"}</Text>
      <Text style={{ fontSize: 12, color: C.muted }}>{label}</Text>
    </View>
  );
}

export default function Home() {
  const { user } = useAuth();
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try { setD(await api("/api/dashboard")); setErr(""); } catch (e) { setErr(e.message); }
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  const first = (user?.name || "").replace(/^dr\.?\s+/i, "").split(" ")[0];
  const hour = new Date().getHours();
  const greet = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
  const doctor = user?.role === "doctor" || user?.role === "admin";

  return (
    <Screen refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await load(); setRefreshing(false); }} />}>
      <View style={{ gap: 4 }}>
        <Text style={{ fontSize: 24, fontWeight: "800", color: C.ink }}>{greet}, {user?.role === "doctor" ? `Dr ${first}` : first}</Text>
        <P muted>{doctor ? "Scans waiting for your review come first." : "Upload a retina photo to get a screening result with an explanation."}</P>
      </View>
      <ErrorText>{err}</ErrorText>
      {user?.role === "admin" && d?.doctors_pending ? (
        <Notice tone="navy" icon="shield-checkmark-outline">{d.doctors_pending} doctor{d.doctors_pending > 1 ? "s are" : " is"} waiting for licence approval. Open the Approvals tab.</Notice>
      ) : null}
      <View style={{ flexDirection: "row", gap: 10 }}>
        <Stat value={d?.scans_total} label="Scans" />
        <Stat value={d?.scans_week} label="This week" tone={C.teal} />
        {doctor ? <Stat value={d?.needs_review} label="To review" tone={C.amber} /> : <Stat value={d?.by_label?.normal ?? 0} label="Normal" tone={C.green} />}
      </View>
      <Button title="New scan" icon="camera-outline" kind="teal" onPress={() => router.push("/new")} />

      {doctor && d?.attention?.length ? (
        <View style={{ gap: 10 }}>
          <H>Needs review</H>
          {d.attention.map((x) => <ScanRow key={x.id} scan={x} onPress={() => router.push(`/scan/${x.id}`)} />)}
        </View>
      ) : null}

      <View style={{ gap: 10 }}>
        <H>Recent scans</H>
        {d && !d.recent.length ? (
          <Empty icon="eye-outline" title="No scans yet" text="Take or choose a fundus photo to start." />
        ) : (d?.recent || []).map((x) => <ScanRow key={x.id} scan={x} onPress={() => router.push(`/scan/${x.id}`)} />)}
      </View>
      <Card style={{ backgroundColor: C.navySoft, borderColor: C.navySoft }}>
        <P style={{ color: C.navy, fontSize: 13 }}>EyeGuard is a screening aid, not a diagnosis. Always confirm results with an eye specialist.</P>
      </Card>
    </Screen>
  );
}
