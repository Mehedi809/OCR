"use client";

import { useState } from "react";
import { ApiError, request, type Medicine, type MedicineInput } from "@/lib/api";

const EMPTY: MedicineInput = { brand: "", generic: "", company: "", strength: "", form: "" };

export default function MedicineForm({
  medicine,
  onClose,
  onSaved,
}: {
  medicine: Medicine | null; // null = add new
  onClose: () => void;
  onSaved: () => void;
}) {
  const [v, setV] = useState<MedicineInput>(
    medicine
      ? { brand: medicine.brand, generic: medicine.generic, company: medicine.company, strength: medicine.strength, form: medicine.form }
      : EMPTY,
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const set = (k: keyof MedicineInput) => (e: React.ChangeEvent<HTMLInputElement>) => setV({ ...v, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (medicine) await request(`/admin/medicines/${medicine.id}`, { method: "PUT", json: v, auth: true });
      else await request("/admin/medicines", { json: v, auth: true });
      onSaved();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save.");
      setBusy(false);
    }
  }

  return (
    <div className="overlay" onMouseDown={onClose}>
      <form className="modal" onMouseDown={(e) => e.stopPropagation()} onSubmit={submit}>
        <h2>{medicine ? "Edit medicine" : "Add medicine"}</h2>
        <label className="field">
          Brand name *
          <input type="text" value={v.brand} onChange={set("brand")} required maxLength={200} autoFocus placeholder="e.g. Napa" />
        </label>
        <label className="field">
          Generic name
          <input type="text" value={v.generic} onChange={set("generic")} maxLength={200} placeholder="e.g. Paracetamol" />
        </label>
        <label className="field">
          Company
          <input type="text" value={v.company} onChange={set("company")} maxLength={200} placeholder="e.g. Beximco Pharmaceuticals" />
        </label>
        <div className="grid2">
          <label className="field">
            Strength
            <input type="text" value={v.strength} onChange={set("strength")} maxLength={100} placeholder="e.g. 500 mg" />
          </label>
          <label className="field">
            Form
            <input type="text" value={v.form} onChange={set("form")} maxLength={100} placeholder="e.g. Tablet" />
          </label>
        </div>
        {error && <div className="error" role="alert">{error}</div>}
        <div className="row" style={{ justifyContent: "flex-end" }}>
          <button type="button" className="secondary" onClick={onClose}>Cancel</button>
          <button type="submit" disabled={busy}>{busy ? "Saving…" : "Save"}</button>
        </div>
      </form>
    </div>
  );
}
