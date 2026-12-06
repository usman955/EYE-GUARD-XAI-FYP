// Administrator: approve or reject doctors after checking their licence.
import React, { useCallback, useState } from "react";
import { RefreshControl, Text, View } from "react-native";
import { useFocusEffect } from "expo-router";
import { api } from "../../lib/api";
import { C, when } from "../../lib/theme";
import { Button, Card, Empty, ErrorText, Field, Notice, P, Screen } from "../../components/ui";

function Request({ u, onDone }) {
  const [rejecting, setRejecting] = useState(false);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  async function act(kind) {
    setBusy(true); setErr("");
    try {
      await api(`/api/admin/users/${u.id}/${kind}`, { method: "POST", json: kind === "reject" ? { note } : {} });
      onDone();
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  }
  return (
    <Card>
      <Text style={{ fontWeight: "800", fontSize: 16, color: C.ink }}>{u.name}</Text>
      <P muted>{u.email}</P>
      <P><Text style={{ fontWeight: "700" }}>{u.licence_authority || "Licence"}:</Text> {u.pmdc_number}</P>
      <P>{[u.institution, u.specialty].filter(Boolean).join(" · ")}</P>
      <P muted style={{ fontSize: 12 }}>Requested {when(u.created_at)}</P>
      {rejecting ? (
        <>
          <Field label="Reason (shown to the doctor)" value={note} onChangeText={setNote} multiline placeholder="e.g. Licence number not found on the PMDC register" />
          <View style={{ flexDirection: "row", gap: 10 }}>
            <Button title="Cancel" kind="quiet" onPress={() => setRejecting(false)} style={{ flex: 1 }} />
            <Button title="Reject" kind="danger" onPress={() => act("reject")} loading={busy} disabled={!note.trim()} style={{ flex: 1 }} />
          </View>
        </>
      ) : (
        <View style={{ flexDirection: "row", gap: 10 }}>
          <Button title="Reject" kind="danger" onPress={() => setRejecting(true)} style={{ flex: 1 }} />
          <Button title="Approve" kind="teal" icon="checkmark" onPress={() => act("approve")} loading={busy} style={{ flex: 1 }} />
        </View>
      )}
      <ErrorText>{err}</ErrorText>
    </Card>
  );
}

export default function Approvals() {
  const [users, setUsers] = useState(null);
  const [err, setErr] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const load = useCallback(async () => {
    try { setUsers(await api("/api/admin/users")); setErr(""); } catch (e) { setErr(e.message); }
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const pending = (users || []).filter((u) => u.status === "pending");
  return (
    <Screen refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await load(); setRefreshing(false); }} />}>
      <Notice tone="navy" icon="shield-checkmark-outline">Check each licence with its issuing authority (PMDC for Pakistan) and that the name matches before approving.</Notice>
      <ErrorText>{err}</ErrorText>
      {users && !pending.length ? <Empty icon="checkmark-done-outline" title="No pending requests" text="New doctor sign-ups appear here." /> : null}
      {pending.map((u) => <Request key={u.id} u={u} onDone={load} />)}
    </Screen>
  );
}
