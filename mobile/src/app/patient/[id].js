// One patient: details, history, and their scans (both eyes).
import React, { useCallback, useState } from "react";
import { RefreshControl, Text, View } from "react-native";
import { router, Stack, useFocusEffect, useLocalSearchParams } from "expo-router";
import { api } from "../../lib/api";
import { C } from "../../lib/theme";
import { Button, Card, Empty, ErrorText, H, Loading, P, ScanRow, Screen } from "../../components/ui";

export default function Patient() {
  const { id } = useLocalSearchParams();
  const [p, setP] = useState(null);
  const [err, setErr] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const load = useCallback(async () => {
    try { setP(await api(`/api/patients/${id}`)); setErr(""); } catch (e) { setErr(e.message); }
  }, [id]);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  if (!p && !err) return <Loading />;
  return (
    <Screen refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await load(); setRefreshing(false); }} />}>
      <Stack.Screen options={{ title: p ? p.name : "Patient" }} />
      <ErrorText>{err}</ErrorText>
      {p ? (
        <>
          <Card>
            <Text style={{ fontSize: 20, fontWeight: "800", color: C.ink }}>{p.name}</Text>
            <P muted>{[p.code, p.mrn ? `MRN ${p.mrn}` : null, p.age ? `${p.age} years` : null, p.sex].filter(Boolean).join(" · ")}</P>
            <View style={{ flexDirection: "row", gap: 8, flexWrap: "wrap" }}>
              {p.diabetes ? <Text style={chip}>Diabetes</Text> : null}
              {p.hypertension ? <Text style={chip}>Hypertension</Text> : null}
              {!p.diabetes && !p.hypertension ? <P muted>No diabetes or hypertension recorded.</P> : null}
            </View>
            {p.notes ? <P>{p.notes}</P> : null}
          </Card>
          <Button title="New scan for this patient" icon="camera-outline" kind="teal" onPress={() => router.push({ pathname: "/new", params: { patient: String(p.id) } })} />
          <H>Scans</H>
          {p.scans.length ? p.scans.map((sc) => <ScanRow key={sc.id} scan={sc} onPress={() => router.push(`/scan/${sc.id}`)} />)
            : <Empty icon="eye-outline" title="No scans yet" text="Scans you add for this patient appear here." />}
        </>
      ) : null}
    </Screen>
  );
}

const chip = { backgroundColor: C.amberSoft, color: C.amber, fontWeight: "700", fontSize: 12, paddingHorizontal: 10, paddingVertical: 4, borderRadius: 999, overflow: "hidden" };
