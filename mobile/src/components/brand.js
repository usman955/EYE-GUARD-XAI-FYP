// EyeGuard header block and the "Server: … Change" link used on the sign-in screens.
import React from "react";
import { Pressable, Text, View } from "react-native";
import { router } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { useAuth } from "../lib/auth";
import { C } from "../lib/theme";
import { s } from "./ui";

export function Brand({ subtitle }) {
  return (
    <View style={{ backgroundColor: C.navy, borderRadius: 18, padding: 22, gap: 8 }}>
      <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
        <View style={{ width: 40, height: 40, borderRadius: 20, backgroundColor: "#F2A64E", alignItems: "center", justifyContent: "center" }}>
          <Ionicons name="eye" size={22} color={C.navy} />
        </View>
        <Text style={{ color: "#fff", fontSize: 24, fontWeight: "800" }}>EyeGuard</Text>
      </View>
      <Text style={{ color: "#DCE6F2", fontSize: 15, lineHeight: 21 }}>{subtitle}</Text>
    </View>
  );
}

export function ServerChip() {
  const { server } = useAuth();
  return (
    <Pressable onPress={() => router.push("/server")} style={{ flexDirection: "row", alignItems: "center", gap: 6, alignSelf: "center", padding: 8 }}>
      <Ionicons name="server-outline" size={14} color={C.muted} />
      <Text style={s.hint}>Server: {server}</Text>
      <Text style={[s.hint, { color: C.navy, fontWeight: "700" }]}>Change</Text>
    </Pressable>
  );
}

