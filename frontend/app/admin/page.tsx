"use client";

import { useEffect, useState } from "react";
import AdminDashboard from "@/components/AdminDashboard";
import AdminLogin from "@/components/AdminLogin";
import { AUTH_EXPIRED, tokenStore } from "@/lib/api";

export default function AdminPage() {
  const [ready, setReady] = useState(false);
  const [signedIn, setSignedIn] = useState(false);

  useEffect(() => {
    setSignedIn(!!tokenStore.get());
    setReady(true);
    const expired = () => setSignedIn(false); // the server rejected our token
    window.addEventListener(AUTH_EXPIRED, expired);
    return () => window.removeEventListener(AUTH_EXPIRED, expired);
  }, []);

  if (!ready) return null;
  return signedIn ? <AdminDashboard onLogout={() => setSignedIn(false)} /> : <AdminLogin onLogin={() => setSignedIn(true)} />;
}
