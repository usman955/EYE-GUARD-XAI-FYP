// Screens shown before sign-in. A signed-in user is sent straight to the app.
import React from "react";
import { Redirect, Stack } from "expo-router";
import { useAuth } from "../../lib/auth";
import { C } from "../../lib/theme";

export default function AuthLayout() {
  const { ready, user } = useAuth();
  if (ready && user) return <Redirect href="/home" />;
  return <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: C.bg } }} />;
}
