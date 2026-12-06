// Bottom tabs after sign-in. Patients tab: doctors only. Approvals tab: administrator only.
import React from "react";
import { Redirect } from "expo-router";
import { Tabs } from "expo-router/js-tabs";
import { Ionicons } from "@expo/vector-icons";
import { useAuth } from "../../lib/auth";
import { C } from "../../lib/theme";
import { Loading } from "../../components/ui";

const icon = (name) => ({ color, size }) => <Ionicons name={name} size={size} color={color} />;

export default function TabsLayout() {
  const { ready, user } = useAuth();
  if (!ready) return <Loading />;
  if (!user) return <Redirect href="/login" />;
  const doctor = user.role === "doctor" || user.role === "admin";
  return (
    <Tabs screenOptions={{
      tabBarActiveTintColor: C.navy, tabBarInactiveTintColor: "#94A3B8",
      headerStyle: { backgroundColor: "#fff" }, headerTitleStyle: { fontWeight: "700", color: C.ink },
      sceneStyle: { backgroundColor: C.bg },
    }}>
      <Tabs.Screen name="home" options={{ title: "Home", tabBarIcon: icon("home-outline") }} />
      <Tabs.Screen name="scans" options={{ title: "Scans", tabBarIcon: icon("albums-outline") }} />
      <Tabs.Screen name="new" options={{ title: "New scan", tabBarLabel: "New", tabBarIcon: icon("add-circle-outline") }} />
      <Tabs.Screen name="patients" options={{ title: "Patients", tabBarIcon: icon("people-outline"), href: doctor ? undefined : null }} />
      <Tabs.Screen name="approvals" options={{ title: "Approvals", tabBarLabel: "Verify", tabBarIcon: icon("shield-checkmark-outline"), href: user.role === "admin" ? undefined : null }} />
      <Tabs.Screen name="learn" options={{ title: "Learn", tabBarIcon: icon("book-outline") }} />
      <Tabs.Screen name="account" options={{ title: "Account", tabBarIcon: icon("person-circle-outline") }} />
    </Tabs>
  );
}
