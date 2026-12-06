// Doctor adds a patient record (gets an EyeGuard ID like EG-000001).
import React, { useState } from "react";
import { Switch, Text, View } from "react-native";
import { router } from "expo-router";
import { api } from "../../lib/api";
import { C } from "../../lib/theme";
import { Button, Card, ErrorText, Field, Screen, Segmented } from "../../components/ui";

function Toggle({ label, value, onChange }) {
  return (
    <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
      <Text style={{ fontSize: 15, color: C.ink }}>{label}</Text>
      <Switch value={value} onValueChange={onChange} trackColor={{ true: C.teal }} />
    </View>
  );
}

export default function NewPatient() {
  const [f, setF] = useState({ name: "", mrn: "", age: "", sex: "", diabetes: false, hypertension: false, notes: "" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const set = (k) => (v) => setF((o) => ({ ...o, [k]: v }));

  async function save() {
    setErr(""); setBusy(true);
    try {
      const body = { name: f.name.trim(), mrn: f.mrn.trim() || null, age: f.age ? Number(f.age) : null, sex: f.sex || null,
        diabetes: f.diabetes, hypertension: f.hypertension, notes: f.notes.trim() || null };
      const p = await api("/api/patients", { method: "POST", json: body });
      router.replace(`/patient/${p.id}`);
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  }

  return (
    <Screen>
      <Card>
        <Field label="Full name" value={f.name} onChangeText={set("name")} placeholder="Patient name" />
        <Field label="Hospital MRN (optional)" value={f.mrn} onChangeText={set("mrn")} />
        <Field label="Age" value={f.age} onChangeText={(v) => set("age")(v.replace(/\D/g, "").slice(0, 3))} keyboardType="number-pad" />
        <Text style={{ fontSize: 13, fontWeight: "600", color: C.ink }}>Sex</Text>
        <Segmented options={[["male", "Male"], ["female", "Female"], ["other", "Other"]]} value={f.sex} onChange={set("sex")} />
        <Toggle label="Diabetes" value={f.diabetes} onChange={set("diabetes")} />
        <Toggle label="Hypertension" value={f.hypertension} onChange={set("hypertension")} />
        <Field label="Notes (optional)" value={f.notes} onChangeText={set("notes")} multiline />
        <ErrorText>{err}</ErrorText>
        <Button title="Save patient" onPress={save} loading={busy} disabled={!f.name.trim()} />
      </Card>
    </Screen>
  );
}
