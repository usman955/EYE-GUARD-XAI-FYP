// First screen: wait for the saved session, then go to the app or to sign-in.
import React from "react";
import { Redirect } from "expo-router";
import { useAuth } from "../lib/auth";
import { Loading } from "../components/ui";

export default function Index() {
  const { ready, user } = useAuth();
  if (!ready) return <Loading />;
  return <Redirect href={user ? "/home" : "/login"} />;
}
