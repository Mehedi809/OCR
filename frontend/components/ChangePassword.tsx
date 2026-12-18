"use client";

import { useState } from "react";
import { ApiError, request, tokenStore } from "@/lib/api";

export default function ChangePassword({ onClose }: { onClose: () => void }) {
  const [oldPw, setOldPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const r = await request<{ token: string }>("/auth/change-password", {
        json: { old_password: oldPw, new_password: newPw },
        auth: true,
      });
      tokenStore.set(r.token); // the old token is revoked, keep this session signed in
      setDone(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not change the password.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="overlay" onMouseDown={onClose}>
      <form className="modal" onMouseDown={(e) => e.stopPropagation()} onSubmit={submit}>
        <h2>Change password</h2>
        {done ? (
          <>
            <div className="ok">Password changed.</div>
            <button type="button" onClick={onClose}>Close</button>
          </>
        ) : (
          <>
            <label className="field">
              Current password
              <input type="password" value={oldPw} onChange={(e) => setOldPw(e.target.value)} autoComplete="current-password" required autoFocus />
            </label>
            <label className="field">
              New password (at least 8 characters)
              <input type="password" value={newPw} onChange={(e) => setNewPw(e.target.value)} autoComplete="new-password" required minLength={8} />
            </label>
            {error && <div className="error" role="alert">{error}</div>}
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="secondary" onClick={onClose}>Cancel</button>
              <button type="submit" disabled={busy}>{busy ? "Saving…" : "Change password"}</button>
            </div>
          </>
        )}
      </form>
    </div>
  );
}
