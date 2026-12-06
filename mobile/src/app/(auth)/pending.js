// Shown to a doctor whose licence is waiting for the administrator.
import React from "react";
import { Text, View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { C } from "../../lib/theme";
import { Button, Card, P, Screen } from "../../components/ui";

export default function Pending() {
  const { message } = useLocalSearchParams();
  return (
    <Screen edges={["top", "bottom"]}>
      <Card style={{ alignItems: "center", gap: 12, paddingVertical: 28, marginTop: 40 }}>
        <View style={{ width: 64, height: 64, borderRadius: 32, backgroundColor: C.tealSoft, alignItems: "center", justifyContent: "center" }}>
          <Ionicons name="time-outline" size={32} color={C.teal} />
        </View>
        <Text style={{ fontSize: 20, fontWeight: "800", color: C.ink }}>Request sent</Text>
        <P style={{ textAlign: "center" }}>{message || "You can sign in once the administrator has verified your licence."}</P>
        <P muted style={{ textAlign: "center", fontSize: 13 }}>The administrator checks your licence number with the issuing authority (PMDC for Pakistan).</P>
        <Button title="Back to sign in" onPress={() => router.replace("/login")} style={{ alignSelf: "stretch" }} />
      </Card>
    </Screen>
  );
}
