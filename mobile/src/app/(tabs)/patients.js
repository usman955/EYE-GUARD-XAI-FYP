// Doctor's patient list with search.
import React, { useCallback, useState } from "react";
import { FlatList, Pressable, RefreshControl, Text, View } from "react-native";
import { router, useFocusEffect } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import { api } from "../../lib/api";
import { C, NAMES, when } from "../../lib/theme";
import { Button, Empty, ErrorText, Field } from "../../components/ui";

export default function Patients() {
  const [q, setQ] = useState("");
  const [rows, setRows] = useState([]);
  const [err, setErr] = useState("");
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try { setRows(await api(`/api/patients?q=${encodeURIComponent(q)}`)); setErr(""); } catch (e) { setErr(e.message); }
  }, [q]);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: C.bg }} edges={["bottom"]}>
      <View style={{ padding: 16, gap: 10, paddingBottom: 6 }}>
        <Field value={q} onChangeText={setQ} placeholder="Search name, EyeGuard ID or MRN" onSubmitEditing={load} returnKeyType="search" />
        <Button title="New patient" icon="person-add-outline" onPress={() => router.push("/patient/new")} />
        <ErrorText>{err}</ErrorText>
      </View>
      <FlatList data={rows} keyExtractor={(p) => String(p.id)} contentContainerStyle={{ padding: 16, paddingTop: 6, gap: 10, paddingBottom: 32 }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await load(); setRefreshing(false); }} />}
        ListEmptyComponent={<Empty icon="people-outline" title={q ? "No matching patients" : "No patients yet"} text="Add a patient to keep their scans together." />}
        renderItem={({ item: p }) => (
          <Pressable onPress={() => router.push(`/patient/${p.id}`)}
            style={({ pressed }) => [{ backgroundColor: "#fff", borderRadius: 12, borderWidth: 1, borderColor: C.line, padding: 14, flexDirection: "row", gap: 12, alignItems: "center" }, pressed && { opacity: 0.8 }]}>
            <View style={{ width: 42, height: 42, borderRadius: 21, backgroundColor: C.tealSoft, alignItems: "center", justifyContent: "center" }}>
              <Text style={{ color: C.teal, fontWeight: "800" }}>{p.name.split(" ").map((w) => w[0]).slice(0, 2).join("").toUpperCase()}</Text>
            </View>
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={{ fontWeight: "700", color: C.ink, fontSize: 15 }}>{p.name}</Text>
              <Text style={{ fontSize: 12, color: C.muted }}>
                {[p.code, p.age ? `${p.age} y` : null, p.sex, p.diabetes ? "diabetes" : null, p.hypertension ? "hypertension" : null].filter(Boolean).join(" · ")}
              </Text>
              <Text style={{ fontSize: 12, color: C.muted }}>
                {p.scan_count ? `${p.scan_count} scan${p.scan_count > 1 ? "s" : ""} · last: ${p.last_scan?.uncertain ? "Uncertain" : NAMES[p.last_scan?.label] || ""} (${when(p.last_scan?.created_at).split(" · ")[0]})` : "No scans yet"}
              </Text>
            </View>
            <Ionicons name="chevron-forward" size={18} color={C.muted} />
          </Pressable>
        )} />
    </SafeAreaView>
  );
}
