// Root of the app: login state for every screen, and the stack of pages that open on top of the tabs.
import React from "react";
import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { AuthProvider } from "../lib/auth";
import { C } from "../lib/theme";

export default function RootLayout() {
  return (
    <SafeAreaProvider>
      <AuthProvider>
        <StatusBar style="dark" />
        <Stack screenOptions={{
          headerStyle: { backgroundColor: "#fff" }, headerTintColor: C.navy,
          headerTitleStyle: { fontWeight: "700", color: C.ink }, contentStyle: { backgroundColor: C.bg },
        }}>
          <Stack.Screen name="index" options={{ headerShown: false }} />
          <Stack.Screen name="(auth)" options={{ headerShown: false }} />
          <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
          <Stack.Screen name="scan/[id]" options={{ title: "Screening result" }} />
          <Stack.Screen name="patient/[id]" options={{ title: "Patient" }} />
          <Stack.Screen name="patient/new" options={{ title: "New patient" }} />
          <Stack.Screen name="server" options={{ title: "Server address" }} />
        </Stack>
      </AuthProvider>
    </SafeAreaProvider>
  );
}
