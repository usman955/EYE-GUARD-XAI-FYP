// Screening result: photo + Grad-CAM heatmap, verdict and risk, scores, uncertainty,
// explanation (doctor / patient, English / Urdu), chatbot, doctor notes, PDF report.
import React, { useCallback, useEffect, useState } from "react";
import { Alert, Image, Linking, Platform, Pressable, Text, TextInput, View } from "react-native";
import { router, Stack, useFocusEffect, useLocalSearchParams } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api, getServer, imageUri } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { C, NAMES, pct, when } from "../../lib/theme";
import { Button, Card, ErrorText, Field, H, Loading, Notice, P, RiskBadge, ScoreBars, Screen, Segmented, s } from "../../components/ui";

const SIZE = 280;

function Viewer({ scan }) {
  const [mode, setMode] = useState("blend");
  const photo = imageUri(scan.images?.preprocessed);
  const heat = imageUri(scan.images?.gradcam);
  const opacity = { photo: 0, blend: 0.65, heat: 1 }[mode];
  return (
    <Card style={{ alignItems: "center" }}>
      <View style={{ width: SIZE, height: SIZE, borderRadius: SIZE / 2, overflow: "hidden", backgroundColor: "#000" }}>
        {photo ? <Image source={{ uri: photo }} style={{ position: "absolute", width: SIZE, height: SIZE }} /> : null}
        {heat ? <Image source={{ uri: heat }} style={{ position: "absolute", width: SIZE, height: SIZE, opacity }} /> : null}
      </View>
      {heat ? (
        <>
          <View style={{ alignSelf: "stretch" }}>
            <Segmented options={[["photo", "Photo"], ["blend", "Blend"], ["heat", "Heatmap"]]} value={mode} onChange={setMode} />
          </View>
          <P muted style={{ fontSize: 12, textAlign: "center" }}>
            Circles mark the optic disc and the macula. Warm colours show the areas that influenced the result most; they are not a map of damage.
          </P>
        </>
      ) : null}
    </Card>
  );
}

function Explanation({ scanId, canDoctor, defaultLang }) {
  const [aud, setAud] = useState(canDoctor ? "doctor" : "patient");
  const [lang, setLang] = useState(defaultLang || "en");
  const [ex, setEx] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    setEx(null);
    api(`/api/scans/${scanId}/explain?audience=${aud}&language=${aud === "doctor" ? "en" : lang}`)
      .then((j) => { setEx(j); setErr(""); }).catch((e) => setErr(e.message));
  }, [scanId, aud, lang]);
  const rtl = ex?.language === "ur";
  const al = { textAlign: rtl ? "right" : "left" };
  return (
    <Card>
      <H>Explanation</H>
      {canDoctor ? <Segmented options={[["doctor", "Clinical"], ["patient", "For the patient"]]} value={aud} onChange={setAud} /> : null}
      {aud === "patient" ? <Segmented options={[["en", "English"], ["ur", "اردو"]]} value={lang} onChange={setLang} /> : null}
      <ErrorText>{err}</ErrorText>
      {!ex && !err ? <Loading /> : null}
      {(ex?.sections || []).map((sec, i) => (
        <View key={i} style={{ gap: 6 }}>
          <Text style={[{ fontWeight: "800", color: C.navy, fontSize: 15 }, al]}>{sec.title}</Text>
          {sec.items ? sec.items.map((t, j) => (
            <View key={j} style={{ flexDirection: rtl ? "row-reverse" : "row", gap: 8 }}>
              <Text style={{ color: C.teal }}>•</Text>
              <Text style={[{ flex: 1, fontSize: 14, lineHeight: 21, color: C.ink }, al]}>{t}</Text>
            </View>
          )) : <Text style={[{ fontSize: 14, lineHeight: 21, color: C.ink }, al]}>{sec.text}</Text>}
        </View>
      ))}
      {ex?.disclaimer ? <P muted style={[{ fontSize: 12 }, al]}>{ex.disclaimer}</P> : null}
    </Card>
  );
}

const SUGGEST = {
  patient: { en: ["What does my result mean?", "What are the symptoms?", "How can I prevent it?", "What should I do next?"],
             ur: ["میرے نتیجے کا کیا مطلب ہے؟", "اس کی علامات کیا ہیں؟", "اس سے کیسے بچا جائے؟", "اب مجھے کیا کرنا چاہیے؟"] },
  doctor: { en: ["Summarise this case", "Differential diagnosis?", "Recommended work-up?", "How reliable is this result?"] },
};

function Chat({ scanId, canDoctor, defaultLang }) {
  const [aud, setAud] = useState(canDoctor ? "doctor" : "patient");
  const [lang, setLang] = useState(defaultLang || "en");
  const [msgs, setMsgs] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const language = aud === "doctor" ? "en" : lang;
  useEffect(() => {
    api(`/api/scans/${scanId}/chat?audience=${aud}&language=${language}`).then(setMsgs).catch(() => setMsgs([]));
  }, [scanId, aud, language]);

  async function send(q) {
    const message = (q ?? text).trim();
    if (!message || busy) return;
    setErr(""); setBusy(true); setText("");
    setMsgs((m) => [...m, { id: `u${Date.now()}`, role: "user", content: message }]);
    try {
      const r = await api(`/api/scans/${scanId}/chat`, { method: "POST", json: { audience: aud, language, message }, timeout: 240000 });
      setMsgs((m) => [...m, { id: `a${Date.now()}`, role: "assistant", content: r?.reply || "", safety: r?.safety }]);
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  }

  const rtl = language === "ur";
  return (
    <Card>
      <H>Ask about this result</H>
      {canDoctor ? <Segmented options={[["doctor", "Clinical assistant"], ["patient", "Patient mode"]]} value={aud} onChange={setAud} /> : null}
      {aud === "patient" ? <Segmented options={[["en", "English"], ["ur", "اردو"]]} value={lang} onChange={setLang} /> : null}
      {msgs.map((m) => (
        <View key={m.id} style={{ alignSelf: m.role === "user" ? "flex-end" : "flex-start", maxWidth: "88%",
          backgroundColor: m.role === "user" ? C.navy : m.safety ? C.amberSoft : C.navySoft, borderRadius: 14, padding: 10 }}>
          <Text style={{ color: m.role === "user" ? "#fff" : C.ink, fontSize: 14, lineHeight: 20, textAlign: rtl ? "right" : "left" }}>{m.content}</Text>
        </View>
      ))}
      {busy ? <P muted>Thinking…</P> : null}
      {!msgs.length ? (
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
          {(SUGGEST[aud][language] || SUGGEST[aud].en).map((q) => (
            <Pressable key={q} onPress={() => send(q)} style={{ borderWidth: 1, borderColor: C.line, borderRadius: 999, paddingHorizontal: 12, paddingVertical: 7, backgroundColor: "#fff" }}>
              <Text style={{ fontSize: 13, color: C.navy }}>{q}</Text>
            </Pressable>
          ))}
        </View>
      ) : null}
      <ErrorText>{err}</ErrorText>
      <View style={{ flexDirection: "row", gap: 8, alignItems: "center" }}>
        <TextInput value={text} onChangeText={setText} placeholder={rtl ? "اپنا سوال لکھیں" : "Type a question"} placeholderTextColor="#9CA3AF"
          style={[s.input, { flex: 1, textAlign: rtl ? "right" : "left" }]} onSubmitEditing={() => send()} returnKeyType="send" />
        <Pressable onPress={() => send()} disabled={busy || !text.trim()} accessibilityLabel="Send"
          style={{ width: 46, height: 46, borderRadius: 23, backgroundColor: C.teal, alignItems: "center", justifyContent: "center", opacity: busy || !text.trim() ? 0.5 : 1 }}>
          <Ionicons name="send" size={18} color="#fff" />
        </Pressable>
      </View>
      <P muted style={{ fontSize: 12 }}>The assistant never gives medicine doses or a diagnosis. In an emergency, see a doctor immediately.</P>
    </Card>
  );
}

function DoctorNotes({ scan, onSaved }) {
  const [notes, setNotes] = useState(scan.doctor_notes || "");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  async function save(reviewed) {
    setBusy(true); setErr("");
    try { onSaved(await api(`/api/scans/${scan.id}`, { method: "PATCH", json: { doctor_notes: notes, reviewed } })); }
    catch (e) { setErr(e.message); } finally { setBusy(false); }
  }
  return (
    <Card>
      <H>Doctor's review</H>
      {scan.reviewed_at ? <Notice tone="teal" icon="checkmark-circle-outline">Reviewed {when(scan.reviewed_at)}</Notice> : null}
      <Field value={notes} onChangeText={setNotes} multiline placeholder="Clinical notes, findings, plan…" />
      <ErrorText>{err}</ErrorText>
      <View style={{ flexDirection: "row", gap: 10 }}>
        <Button title="Save notes" kind="quiet" onPress={() => save(undefined)} loading={busy} style={{ flex: 1 }} />
        <Button title={scan.reviewed_at ? "Mark unreviewed" : "Mark reviewed"} kind={scan.reviewed_at ? "quiet" : "teal"}
          onPress={() => save(!scan.reviewed_at)} loading={busy} style={{ flex: 1 }} />
      </View>
    </Card>
  );
}

export default function ScanResult() {
  const { id } = useLocalSearchParams();
  const { user } = useAuth();
  const [scan, setScan] = useState(null);
  const [err, setErr] = useState("");
  const [pdfBusy, setPdfBusy] = useState(false);
  const canDoctor = user?.role === "doctor" || user?.role === "admin";

  const load = useCallback(async () => {
    try { setScan(await api(`/api/scans/${id}`)); setErr(""); } catch (e) { setErr(e.message); }
  }, [id]);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  async function openPdf() {
    setPdfBusy(true);
    try {
      const j = await api(`/api/scans/${id}/report-link?audience=${canDoctor ? "doctor" : "patient"}`, { method: "POST" });
      await Linking.openURL(getServer() + j.url);
    } catch (e) { setErr(e.message); } finally { setPdfBusy(false); }
  }

  async function remove() {
    const go = async () => {
      try { await api(`/api/scans/${id}`, { method: "DELETE" }); router.back(); } catch (e) { setErr(e.message); }
    };
    if (Platform.OS === "web") { if (globalThis.confirm && globalThis.confirm("Delete this scan?")) go(); return; }
    Alert.alert("Delete this scan?", "The photo, result and chat will be removed.", [{ text: "Cancel", style: "cancel" }, { text: "Delete", style: "destructive", onPress: go }]);
  }

  if (!scan && !err) return <Loading />;
  if (!scan) return <Screen><ErrorText>{err}</ErrorText></Screen>;
  const r = scan.result || {};
  const label = r.uncertain ? "Uncertain" : (r.display_name || NAMES[r.label] || r.label);
  const mcWarn = (r.warnings || []).some((w) => w.startsWith("Monte Carlo"));
  const mc = r.mc_dropout;
  const top = r.top_class;

  return (
    <Screen>
      <Stack.Screen options={{ title: `Scan #${scan.id}` }} />
      <Viewer scan={scan} />

      <Card>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
          <Text style={{ fontSize: 24, fontWeight: "800", color: r.uncertain ? C.amber : C.ink, flexShrink: 1 }}>{label}</Text>
          <RiskBadge risk={scan.risk} big />
        </View>
        <P muted>
          {r.uncertain
            ? (mcWarn ? `Closest match ${NAMES[top] || top} at ${pct(r.confidence)}, but the repeated checks disagreed too much to give an answer.`
              : `Closest match ${NAMES[top] || top} at ${pct(r.confidence)}, below the 60% confidence needed for an answer.`)
            : `Confidence ${pct(r.confidence)}`}
        </P>
        {scan.risk?.advice ? <P>{scan.risk.advice}</P> : null}
        {r.uncertain ? <Notice tone="amber">The result is not certain enough to rely on. This photo should be reviewed by an eye specialist.</Notice> : null}
        {mc ? (
          <P muted style={{ fontSize: 13 }}>
            Consistency check (Monte Carlo Dropout): {pct(mc.top_agreement, 0)} of {mc.samples} repeated passes gave {NAMES[mc.top_class] || mc.top_class}
            {canDoctor ? `; model uncertainty (mutual information) ${Number(mc.mutual_information).toFixed(3)}.` : "."}
          </P>
        ) : null}
        <P muted style={{ fontSize: 12 }}>
          {[scan.patient ? `${scan.patient.name} · ${scan.patient.code}` : null, scan.eye !== "unknown" ? `${scan.eye} eye` : null, when(scan.created_at)].filter(Boolean).join(" · ")}
        </P>
      </Card>

      {(r.warnings || []).filter((w) => !w.startsWith("Monte Carlo")).map((w, i) => <Notice key={i} tone="amber" icon="warning-outline">{w}</Notice>)}

      <Card>
        <H>Scores</H>
        <ScoreBars probs={r.probabilities} top={r.uncertain ? null : r.label} />
        <P muted style={{ fontSize: 12 }}>Calibrated scores (temperature scaling). They show the model's confidence, not the chance of having the disease.</P>
      </Card>

      <Explanation scanId={scan.id} canDoctor={canDoctor} defaultLang={user?.language} />
      <Chat scanId={scan.id} canDoctor={canDoctor} defaultLang={user?.language} />
      {canDoctor ? <DoctorNotes scan={scan} onSaved={setScan} /> : null}

      <ErrorText>{err}</ErrorText>
      <Button title="Open PDF report" icon="document-text-outline" kind="quiet" onPress={openPdf} loading={pdfBusy} />
      <Button title="Delete scan" icon="trash-outline" kind="danger" onPress={remove} />
      <P muted style={{ textAlign: "center", fontSize: 12 }}>{r.disclaimer || "Research prototype — not a medical diagnosis."}</P>
    </Screen>
  );
}
