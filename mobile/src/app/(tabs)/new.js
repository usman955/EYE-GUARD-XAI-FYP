// New scan: take or choose a fundus photo, pick the eye (and the patient for doctors), upload.
import React, { useCallback, useState } from "react";
import { Image, Platform, Pressable, Text, View } from "react-native";
import { router, useFocusEffect, useLocalSearchParams } from "expo-router";
import * as ImagePicker from "expo-image-picker";
import { Ionicons } from "@expo/vector-icons";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { C } from "../../lib/theme";
import { Button, Card, ErrorText, Field, H, Notice, P, Screen, Segmented } from "../../components/ui";

// FormData file part: phones send {uri, name, type}; a web browser needs a real Blob
async function filePart(asset) {
  const name = asset.fileName || `fundus-${Date.now()}.jpg`;
  const type = asset.mimeType || (name.toLowerCase().endsWith(".png") ? "image/png" : "image/jpeg");
  if (Platform.OS === "web") {
    const blob = await (await fetch(asset.uri)).blob();
    return [blob, name];
  }
  return [{ uri: asset.uri, name, type }, undefined];
}

export default function NewScan() {
  const { user } = useAuth();
  const params = useLocalSearchParams();
  const doctor = user?.role === "doctor" || user?.role === "admin";
  const [asset, setAsset] = useState(null);
  const [eye, setEye] = useState("unknown");
  const [patients, setPatients] = useState([]);
  const [patientId, setPatientId] = useState(params.patient ? Number(params.patient) : null);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  useFocusEffect(useCallback(() => {
    if (doctor) api("/api/patients").then(setPatients).catch(() => {});
    if (params.patient) setPatientId(Number(params.patient));
  }, [doctor, params.patient]));

  async function pick(camera) {
    setErr("");
    if (camera) {
      const p = await ImagePicker.requestCameraPermissionsAsync();
      if (Platform.OS !== "web" && !p.granted) { setErr("Camera permission is needed to take a photo."); return; }
    }
    // On phones the photo is also read as base64 and sent as JSON: file uploads from Expo Go on
    // Android can fail with "Network request failed", plain JSON requests do not.
    const opts = { mediaTypes: ["images"], quality: 1, allowsEditing: false, base64: Platform.OS !== "web" };
    const r = camera ? await ImagePicker.launchCameraAsync(opts) : await ImagePicker.launchImageLibraryAsync(opts);
    if (r && !r.canceled && r.assets && r.assets[0]) setAsset(r.assets[0]);
  }

  async function upload() {
    setErr(""); setBusy(true);
    try {
      let s;
      if (Platform.OS !== "web" && asset.base64) {
        s = await api("/api/scans/json", { method: "POST", timeout: 180000, json: {
          image: asset.base64, filename: asset.fileName || null, eye,
          patient_id: doctor && patientId ? patientId : null } });
      } else {
        const fd = new FormData();
        const [part, name] = await filePart(asset);
        if (name) fd.append("file", part, name); else fd.append("file", part);
        fd.append("eye", eye);
        if (doctor && patientId) fd.append("patient_id", String(patientId));
        s = await api("/api/scans", { method: "POST", form: fd, timeout: 180000 });
      }
      setAsset(null); setEye("unknown");
      router.push(`/scan/${s.id}`);
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  }

  const shown = patients.filter((p) => !q || `${p.name} ${p.code} ${p.mrn || ""}`.toLowerCase().includes(q.toLowerCase())).slice(0, 8);
  const chosen = patients.find((p) => p.id === patientId);

  return (
    <Screen>
      <Card>
        <H>1. Fundus photo</H>
        {asset ? (
          <View style={{ alignItems: "center", gap: 10 }}>
            <Image source={{ uri: asset.uri }} style={{ width: 220, height: 220, borderRadius: 110, backgroundColor: "#000" }} resizeMode="cover" />
            <P muted style={{ fontSize: 12 }}>{asset.fileName || "Selected photo"}{asset.width ? ` · ${asset.width}×${asset.height}` : ""}</P>
          </View>
        ) : (
          <View style={{ alignItems: "center", paddingVertical: 18, gap: 8 }}>
            <View style={{ width: 120, height: 120, borderRadius: 60, borderWidth: 2, borderStyle: "dashed", borderColor: C.line, alignItems: "center", justifyContent: "center" }}>
              <Ionicons name="eye-outline" size={44} color={C.muted} />
            </View>
            <P muted style={{ textAlign: "center" }}>A colour photo of the back of the eye (retina), JPEG or PNG.</P>
          </View>
        )}
        <View style={{ flexDirection: "row", gap: 10 }}>
          <Button title="Gallery" icon="images-outline" kind="quiet" onPress={() => pick(false)} style={{ flex: 1 }} />
          <Button title="Camera" icon="camera-outline" kind="quiet" onPress={() => pick(true)} style={{ flex: 1 }} />
        </View>
        {asset && asset.width && Math.min(asset.width, asset.height) < 400 ? (
          <Notice tone="amber">This photo is small ({asset.width}×{asset.height}). Results are more reliable on the original, full-size photo.</Notice>
        ) : null}
      </Card>

      <Card>
        <H>2. Which eye?</H>
        <Segmented options={[["left", "Left"], ["right", "Right"], ["unknown", "Not sure"]]} value={eye} onChange={setEye} />
      </Card>

      {doctor ? (
        <Card>
          <H>3. Patient (optional)</H>
          {chosen ? (
            <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
              <Ionicons name="person-circle-outline" size={28} color={C.teal} />
              <View style={{ flex: 1 }}>
                <Text style={{ fontWeight: "700", color: C.ink }}>{chosen.name}</Text>
                <Text style={{ fontSize: 12, color: C.muted }}>{chosen.code}{chosen.age ? ` · ${chosen.age} y` : ""}</Text>
              </View>
              <Button title="Change" kind="quiet" onPress={() => setPatientId(null)} />
            </View>
          ) : (
            <>
              <Field value={q} onChangeText={setQ} placeholder="Search name, EyeGuard ID or MRN" />
              {shown.map((p) => (
                <Pressable key={p.id} onPress={() => setPatientId(p.id)} style={{ paddingVertical: 8, borderBottomWidth: 1, borderColor: C.line }}>
                  <Text style={{ color: C.ink, fontWeight: "600" }}>{p.name}</Text>
                  <Text style={{ fontSize: 12, color: C.muted }}>{p.code}{p.mrn ? ` · MRN ${p.mrn}` : ""}</Text>
                </Pressable>
              ))}
              <Button title="Add a new patient" icon="person-add-outline" kind="quiet" onPress={() => router.push("/patient/new")} />
            </>
          )}
        </Card>
      ) : null}

      <ErrorText>{err}</ErrorText>
      <Button title={busy ? "Analysing… (a few seconds)" : "Analyse photo"} icon="sparkles-outline" kind="teal" onPress={upload} loading={busy} disabled={!asset} />
      <P muted style={{ fontSize: 12, textAlign: "center" }}>The photo is sent to your EyeGuard server for screening. A screening aid, not a diagnosis.</P>
    </Screen>
  );
}
