// Eye-health guide (English / Urdu): what each disease is, symptoms, prevention, next step.
import React, { useEffect, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { api } from "../../lib/api";
import { C } from "../../lib/theme";
import { Card, ErrorText, Loading, P, Screen, Segmented } from "../../components/ui";

function List({ items, rtl }) {
  return (items || []).map((t, i) => (
    <View key={i} style={{ flexDirection: rtl ? "row-reverse" : "row", gap: 8 }}>
      <Text style={{ color: C.teal }}>•</Text>
      <Text style={{ flex: 1, color: C.ink, fontSize: 14, lineHeight: 21, textAlign: rtl ? "right" : "left" }}>{t}</Text>
    </View>
  ));
}

export default function Learn() {
  const [lang, setLang] = useState("en");
  const [rows, setRows] = useState(null);
  const [open, setOpen] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    setRows(null);
    api(`/api/knowledge?lang=${lang}`).then((r) => { setRows(r); setErr(""); }).catch((e) => setErr(e.message));
  }, [lang]);
  const rtl = lang === "ur";
  const H = { en: ["What it is", "Symptoms", "Prevention", "What to do"], ur: ["یہ کیا ہے", "علامات", "بچاؤ", "کیا کریں"] }[lang];
  return (
    <Screen>
      <Segmented options={[["en", "English"], ["ur", "اردو"]]} value={lang} onChange={setLang} />
      <ErrorText>{err}</ErrorText>
      {!rows && !err ? <Loading /> : (rows || []).map((d) => (
        <Card key={d.key}>
          <Pressable onPress={() => setOpen(open === d.key ? null : d.key)} style={{ flexDirection: rtl ? "row-reverse" : "row", alignItems: "center", gap: 8 }}>
            <Text style={{ flex: 1, fontSize: 17, fontWeight: "800", color: C.navy, textAlign: rtl ? "right" : "left" }}>{d.name}</Text>
            <Ionicons name={open === d.key ? "chevron-up" : "chevron-down"} size={20} color={C.muted} />
          </Pressable>
          <P style={{ textAlign: rtl ? "right" : "left" }}>{d.what}</P>
          {open === d.key ? (
            <View style={{ gap: 8 }}>
              <Text style={{ fontWeight: "700", color: C.ink, textAlign: rtl ? "right" : "left" }}>{H[1]}</Text>
              <List items={d.symptoms} rtl={rtl} />
              <Text style={{ fontWeight: "700", color: C.ink, textAlign: rtl ? "right" : "left" }}>{H[2]}</Text>
              <List items={d.prevention} rtl={rtl} />
              <Text style={{ fontWeight: "700", color: C.ink, textAlign: rtl ? "right" : "left" }}>{H[3]}</Text>
              <P style={{ textAlign: rtl ? "right" : "left" }}>{d.next}</P>
            </View>
          ) : null}
        </Card>
      ))}
    </Screen>
  );
}
