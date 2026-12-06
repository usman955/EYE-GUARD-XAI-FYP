// Reusable building blocks: buttons, text fields, cards, badges, score bars, scan rows.
import React from "react";
import { ActivityIndicator, Image, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import { C, NAMES, RISK, pct, when } from "../lib/theme";
import { imageUri } from "../lib/api";

export function Screen({ children, scroll = true, padded = true, edges = ["bottom"], refreshControl }) {
  const inner = padded ? { padding: 16, gap: 14 } : null;
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: C.bg }} edges={edges}>
      {scroll
        ? <ScrollView contentContainerStyle={[inner, { paddingBottom: 32 }]} keyboardShouldPersistTaps="handled"
            refreshControl={refreshControl}>{children}</ScrollView>
        : <View style={[{ flex: 1 }, inner]}>{children}</View>}
    </SafeAreaView>
  );
}

export function Button({ title, onPress, kind = "primary", icon, loading, disabled, style }) {
  const k = {
    primary: { bg: C.navy, fg: "#fff", border: C.navy },
    teal: { bg: C.teal, fg: "#fff", border: C.teal },
    quiet: { bg: "#fff", fg: C.navy, border: C.line },
    danger: { bg: "#fff", fg: C.red, border: "#F3C4C4" },
  }[kind];
  const off = disabled || loading;
  return (
    <Pressable onPress={onPress} disabled={off} accessibilityRole="button"
      style={({ pressed }) => [s.btn, { backgroundColor: k.bg, borderColor: k.border, opacity: off ? 0.55 : pressed ? 0.85 : 1 }, style]}>
      {loading ? <ActivityIndicator color={k.fg} /> : icon ? <Ionicons name={icon} size={18} color={k.fg} /> : null}
      <Text style={[s.btnText, { color: k.fg }]}>{title}</Text>
    </Pressable>
  );
}

export function Field({ label, hint, style, ...props }) {
  return (
    <View style={{ gap: 6 }}>
      {label ? <Text style={s.label}>{label}</Text> : null}
      <TextInput placeholderTextColor="#9CA3AF" style={[s.input, props.multiline && { minHeight: 90, textAlignVertical: "top" }, style]} {...props} />
      {hint ? <Text style={s.hint}>{hint}</Text> : null}
    </View>
  );
}

export function Segmented({ options, value, onChange }) {
  return (
    <View style={s.seg}>
      {options.map(([v, t]) => (
        <Pressable key={v} onPress={() => onChange(v)} style={[s.segItem, value === v && s.segOn]} accessibilityState={{ selected: value === v }}>
          <Text style={[s.segText, value === v && { color: "#fff" }]}>{t}</Text>
        </Pressable>
      ))}
    </View>
  );
}

export const Card = ({ children, style }) => <View style={[s.card, style]}>{children}</View>;
export const H = ({ children, style }) => <Text style={[s.h, style]}>{children}</Text>;
export const P = ({ children, style, muted }) => <Text style={[s.p, muted && { color: C.muted }, style]}>{children}</Text>;
export const ErrorText = ({ children }) => (children ? <Text style={s.err} accessibilityRole="alert">{children}</Text> : null);

export function Notice({ children, tone = "amber", icon = "information-circle-outline" }) {
  const t = { amber: [C.amber, C.amberSoft], teal: [C.teal, C.tealSoft], red: [C.red, C.redSoft], navy: [C.navy, C.navySoft] }[tone];
  return (
    <View style={[s.notice, { backgroundColor: t[1] }]}>
      <Ionicons name={icon} size={18} color={t[0]} style={{ marginTop: 1 }} />
      <Text style={[s.p, { color: t[0], flex: 1 }]}>{children}</Text>
    </View>
  );
}

export function RiskBadge({ risk, big }) {
  if (!risk) return null;
  const c = RISK[risk.level] || RISK.medium;
  return (
    <View style={[s.badge, { backgroundColor: c.bg }, big && { paddingVertical: 6, paddingHorizontal: 12 }]}>
      <Text style={{ color: c.fg, fontWeight: "700", fontSize: big ? 14 : 12 }}>{risk.label}</Text>
    </View>
  );
}

export function ScoreBars({ probs, top }) {
  const rows = Object.entries(probs || {}).sort((a, b) => b[1] - a[1]);
  return (
    <View style={{ gap: 10 }}>
      {rows.map(([k, v]) => (
        <View key={k} style={{ gap: 4 }}>
          <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
            <Text style={[s.p, k === top && { fontWeight: "700" }]}>{NAMES[k] || k}</Text>
            <Text style={[s.p, { fontVariant: ["tabular-nums"] }, k === top && { fontWeight: "700" }]}>{pct(v)}</Text>
          </View>
          <View style={s.barTrack}>
            <View style={[s.barFill, { width: `${Math.max(1, 100 * v)}%`, backgroundColor: k === top ? C.teal : "#94A3B8" }]} />
          </View>
        </View>
      ))}
    </View>
  );
}

export function ScanRow({ scan, onPress }) {
  return (
    <Pressable onPress={onPress} style={({ pressed }) => [s.row, pressed && { opacity: 0.8 }]} accessibilityRole="button">
      {scan.thumb
        ? <Image source={{ uri: imageUri(scan.thumb, "jpeg") }} style={s.thumb} />
        : <View style={[s.thumb, { alignItems: "center", justifyContent: "center" }]}><Ionicons name="eye-outline" size={22} color={C.muted} /></View>}
      <View style={{ flex: 1, gap: 3 }}>
        <Text style={s.rowTitle}>{scan.uncertain ? "Uncertain" : (scan.display_name || NAMES[scan.label] || scan.label)}</Text>
        <Text style={s.rowSub} numberOfLines={1}>
          {[scan.patient ? `${scan.patient.name} · ${scan.patient.code}` : null, scan.eye !== "unknown" ? `${scan.eye} eye` : null].filter(Boolean).join(" · ") || when(scan.created_at)}
        </Text>
        <Text style={s.rowSub}>{scan.patient ? when(scan.created_at) : ""}</Text>
      </View>
      <View style={{ alignItems: "flex-end", gap: 6 }}>
        <RiskBadge risk={scan.risk} />
        {scan.reviewed ? <Text style={[s.rowSub, { color: C.green }]}>Reviewed</Text> : null}
      </View>
    </Pressable>
  );
}

export function Empty({ icon = "albums-outline", title, text, children }) {
  return (
    <Card style={{ alignItems: "center", paddingVertical: 28, gap: 8 }}>
      <Ionicons name={icon} size={34} color={C.muted} />
      <Text style={s.rowTitle}>{title}</Text>
      {text ? <P muted style={{ textAlign: "center" }}>{text}</P> : null}
      {children}
    </Card>
  );
}

export const Loading = () => (
  <View style={{ flex: 1, alignItems: "center", justifyContent: "center", padding: 40 }}>
    <ActivityIndicator size="large" color={C.navy} />
  </View>
);

export const s = StyleSheet.create({
  btn: { flexDirection: "row", gap: 8, alignItems: "center", justifyContent: "center", paddingVertical: 13, paddingHorizontal: 16, borderRadius: 12, borderWidth: 1 },
  btnText: { fontSize: 15, fontWeight: "700" },
  label: { fontSize: 13, fontWeight: "600", color: C.ink },
  hint: { fontSize: 12, color: C.muted },
  input: { backgroundColor: "#fff", borderWidth: 1, borderColor: C.line, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 11, fontSize: 15, color: C.ink },
  seg: { flexDirection: "row", backgroundColor: "#fff", borderRadius: 10, borderWidth: 1, borderColor: C.line, padding: 3 },
  segItem: { flex: 1, paddingVertical: 9, borderRadius: 8, alignItems: "center" },
  segOn: { backgroundColor: C.navy },
  segText: { fontSize: 14, fontWeight: "600", color: C.ink },
  card: { backgroundColor: C.card, borderRadius: 14, padding: 16, gap: 10, borderWidth: 1, borderColor: C.line },
  h: { fontSize: 17, fontWeight: "700", color: C.ink },
  p: { fontSize: 14, lineHeight: 20, color: C.ink },
  err: { color: C.red, fontSize: 14 },
  notice: { flexDirection: "row", gap: 8, padding: 12, borderRadius: 10 },
  badge: { borderRadius: 999, paddingHorizontal: 9, paddingVertical: 3 },
  barTrack: { height: 8, borderRadius: 4, backgroundColor: "#EEF2F6", overflow: "hidden" },
  barFill: { height: 8, borderRadius: 4 },
  row: { flexDirection: "row", gap: 12, alignItems: "center", backgroundColor: "#fff", padding: 12, borderRadius: 12, borderWidth: 1, borderColor: C.line },
  thumb: { width: 54, height: 54, borderRadius: 27, backgroundColor: "#111" },
  rowTitle: { fontSize: 15, fontWeight: "700", color: C.ink },
  rowSub: { fontSize: 12, color: C.muted },
});
