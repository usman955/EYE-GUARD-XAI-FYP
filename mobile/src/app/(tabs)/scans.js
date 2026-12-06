// All scans the user may see, newest first, with a filter by result.
import React, { useCallback, useState } from "react";
import { FlatList, RefreshControl, ScrollView, Pressable, Text, View } from "react-native";
import { router, useFocusEffect } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import { api } from "../../lib/api";
import { C, NAMES } from "../../lib/theme";
import { Empty, ErrorText, Loading, ScanRow } from "../../components/ui";

const FILTERS = [["", "All"], ["diabetic_retinopathy", "DR"], ["amd", "AMD"], ["glaucoma", "Glaucoma"],
  ["hypertensive_retinopathy", "HR"], ["normal", "Normal"], ["other_disease", "Other"], ["uncertain", "Uncertain"]];

export default function Scans() {
  const [label, setLabel] = useState("");
  const [rows, setRows] = useState(null);
  const [err, setErr] = useState("");
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      setRows(await api(`/api/scans?limit=200${label ? `&label=${label}` : ""}`));
      setErr("");
    } catch (e) { setErr(e.message); }
  }, [label]);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: C.bg }} edges={["bottom"]}>
      <View>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ padding: 12, gap: 8 }}>
          {FILTERS.map(([v, t]) => (
            <Pressable key={v || "all"} onPress={() => setLabel(v)} accessibilityState={{ selected: label === v }}
              style={{ paddingHorizontal: 14, paddingVertical: 8, borderRadius: 999, borderWidth: 1,
                borderColor: label === v ? C.navy : C.line, backgroundColor: label === v ? C.navy : "#fff" }}>
              <Text style={{ color: label === v ? "#fff" : C.ink, fontWeight: "600", fontSize: 13 }}>{t}</Text>
            </Pressable>
          ))}
        </ScrollView>
      </View>
      {err ? <View style={{ paddingHorizontal: 16 }}><ErrorText>{err}</ErrorText></View> : null}
      {rows === null && !err ? <Loading /> : (
        <FlatList data={rows || []} keyExtractor={(x) => String(x.id)}
          contentContainerStyle={{ padding: 16, paddingTop: 4, gap: 10, paddingBottom: 32 }}
          renderItem={({ item }) => <ScanRow scan={item} onPress={() => router.push(`/scan/${item.id}`)} />}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await load(); setRefreshing(false); }} />}
          ListEmptyComponent={<Empty icon="albums-outline" title={label ? `No ${NAMES[label] || label} scans` : "No scans yet"} text="New scans appear here." />} />
      )}
    </SafeAreaView>
  );
}
