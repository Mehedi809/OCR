"use client";

import { useCallback, useEffect, useState } from "react";
import { request, tokenStore, type Stats } from "@/lib/api";
import ChangePassword from "./ChangePassword";
import ImportPanel from "./ImportPanel";
import MedicineList from "./MedicineList";

export default function AdminDashboard({ onLogout }: { onLogout: () => void }) {
  const [tab, setTab] = useState<"list" | "import">("list");
  const [version, setVersion] = useState(0); // bumped whenever the medicine data changes
  const [stats, setStats] = useState<Stats | null>(null);
  const [pw, setPw] = useState(false);

  const refreshStats = useCallback(() => {
    request<Stats>("/admin/stats", { auth: true }).then(setStats).catch(() => {});
  }, []);
  useEffect(() => { refreshStats(); }, [refreshStats, version]);

  const changed = () => setVersion((v) => v + 1);

  async function logout() {
    try { await request("/auth/logout", { method: "POST", auth: true }); } catch {}
    tokenStore.clear();
    onLogout();
  }

  return (
    <>
      <div className="row between" style={{ marginBottom: 14 }}>
        <div>
          <h1 style={{ marginBottom: 0 }}>Admin panel</h1>
          <span className="mute small">Manage the medicines that prescription scans are matched against.</span>
        </div>
        <div className="row">
          <button className="secondary sm" onClick={() => setPw(true)}>Change password</button>
          <button className="secondary sm" onClick={logout}>Log out</button>
        </div>
      </div>

      <div className="stats">
        <div className="stat"><b>{stats?.medicines ?? "–"}</b><span className="mute small">Medicines in database</span></div>
        <div className="stat"><b>{stats?.scans_total ?? "–"}</b><span className="mute small">Total scans</span></div>
        <div className="stat"><b>{stats?.scans_7d ?? "–"}</b><span className="mute small">Scans in the last 7 days</span></div>
      </div>

      <div className="tabs" role="tablist">
        <button role="tab" aria-selected={tab === "list"} className={`tab${tab === "list" ? " active" : ""}`} onClick={() => setTab("list")}>Medicines</button>
        <button role="tab" aria-selected={tab === "import"} className={`tab${tab === "import" ? " active" : ""}`} onClick={() => setTab("import")}>Import / Export</button>
      </div>

      {tab === "list" ? <MedicineList version={version} onChanged={changed} /> : <ImportPanel onImported={changed} />}
      {pw && <ChangePassword onClose={() => setPw(false)} />}
    </>
  );
}
