"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiError, request, type Medicine, type Page } from "@/lib/api";
import MedicineForm from "./MedicineForm";

const PAGE_SIZE = 20;

export default function MedicineList({ version, onChanged }: { version: number; onChanged: () => void }) {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Page<Medicine> | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState<Medicine | null | undefined>(undefined); // undefined = closed, null = new

  useEffect(() => {
    const t = setTimeout(() => { setQuery(search.trim()); setPage(1); }, 300);
    return () => clearTimeout(t);
  }, [search]);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const p = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) });
      if (query) p.set("search", query);
      setData(await request<Page<Medicine>>(`/admin/medicines?${p}`, { auth: true }));
    } catch (e) {
      if (e instanceof ApiError && e.status === 404 && page > 1) setPage(page - 1); // page vanished after a delete
      else setError(e instanceof ApiError ? e.message : "Could not load the list.");
    } finally {
      setLoading(false);
    }
  }, [page, query]);

  useEffect(() => { load(); }, [load, version]);

  async function remove(m: Medicine) {
    if (!window.confirm(`Delete "${m.brand}" (${m.company || "no company"}, ${m.strength || "no strength"})?`)) return;
    try {
      await request(`/admin/medicines/${m.id}`, { method: "DELETE", auth: true });
      onChanged();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not delete.");
    }
  }

  const pages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1;

  return (
    <div className="card">
      <div className="row between" style={{ marginBottom: 12 }}>
        <input type="search" placeholder="Search brand, generic or company…" value={search} onChange={(e) => setSearch(e.target.value)} style={{ maxWidth: 360 }} aria-label="Search medicines" />
        <button onClick={() => setEditing(null)}>+ Add medicine</button>
      </div>
      {error && <div className="error" role="alert">{error}</div>}
      <div className="table-wrap">
        <table>
          <thead>
            <tr><th>Brand</th><th>Generic</th><th>Company</th><th>Strength</th><th>Form</th><th /></tr>
          </thead>
          <tbody>
            {data?.results.map((m) => (
              <tr key={m.id}>
                <td><b>{m.brand}</b></td>
                <td>{m.generic}</td>
                <td>{m.company}</td>
                <td>{m.strength}</td>
                <td>{m.form}</td>
                <td className="actions">
                  <button className="secondary sm" onClick={() => setEditing(m)}>Edit</button>{" "}
                  <button className="danger sm" onClick={() => remove(m)}>Delete</button>
                </td>
              </tr>
            ))}
            {data && data.results.length === 0 && (
              <tr><td colSpan={6} className="mute" style={{ textAlign: "center", padding: 28 }}>
                {query ? "No medicine matches this search." : "No medicines yet. Add one, or use the Import tab to upload a list."}
              </td></tr>
            )}
          </tbody>
        </table>
      </div>
      {loading && !data && <p className="mute">Loading…</p>}
      <div className="pager">
        <span className="mute small">{data ? `${data.count} medicine${data.count === 1 ? "" : "s"}` : ""}</span>
        <div className="row">
          <button className="secondary sm" disabled={page <= 1 || loading} onClick={() => setPage(page - 1)}>← Prev</button>
          <span className="small">Page {page} of {pages}</span>
          <button className="secondary sm" disabled={page >= pages || loading} onClick={() => setPage(page + 1)}>Next →</button>
        </div>
      </div>
      {editing !== undefined && (
        <MedicineForm medicine={editing} onClose={() => setEditing(undefined)} onSaved={() => { setEditing(undefined); onChanged(); }} />
      )}
    </div>
  );
}
