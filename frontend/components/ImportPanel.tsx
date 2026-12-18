"use client";

import { useRef, useState } from "react";
import { ApiError, downloadMedicinesCsv, request, type ImportResult } from "@/lib/api";

const TEMPLATE = "brand,generic,company,strength,form\nNapa,Paracetamol,Beximco Pharmaceuticals,500 mg,Tablet\n";

export default function ImportPanel({ onImported }: { onImported: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<ImportResult | null>(null);

  function downloadTemplate() {
    const url = URL.createObjectURL(new Blob(["\ufeff" + TEMPLATE], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "medicine-template.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  async function upload() {
    if (!file) return;
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const form = new FormData();
      form.append("file", file);
      setResult(await request<ImportResult>("/admin/medicines/import", { form, auth: true }));
      setFile(null);
      if (input.current) input.current.value = "";
      onImported();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Import failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="card">
        <h2>Import medicines from a file</h2>
        <p className="mute">
          Upload a <b>.csv</b> or <b>.xlsx</b> (Excel) file. The first row must be a header with these columns:
          {" "}<code>brand, generic, company, strength, form</code> (only <code>brand</code> is required).
          New medicines are added; a row with the same brand + company + strength as an existing one updates its generic/form.
          Nothing is ever deleted by an import. Scans use the new data immediately.
        </p>
        <div className="row">
          <input ref={input} type="file" accept=".csv,.xlsx,text/csv" onChange={(e) => { setFile(e.target.files?.[0] ?? null); setResult(null); setError(""); }} aria-label="Choose file" />
          <button onClick={upload} disabled={!file || busy}>{busy ? "Importing…" : "Upload & import"}</button>
        </div>
        <p style={{ marginBottom: 0 }}>
          <button className="secondary sm" onClick={downloadTemplate}>Download template CSV</button>
        </p>
        {error && <div className="error" role="alert">{error}</div>}
        {result && (
          <div className="ok" role="status">
            <b>Import finished.</b> Added {result.created} · updated {result.updated} · unchanged {result.unchanged} · skipped {result.skipped}
            {result.errors.length > 0 && (
              <ul>{result.errors.map((m, i) => <li key={i}>{m}</li>)}</ul>
            )}
          </div>
        )}
      </div>
      <div className="card">
        <h2>Export</h2>
        <p className="mute">Download the whole medicine list as a CSV file (opens in Excel).</p>
        <button className="secondary" onClick={() => downloadMedicinesCsv().catch((e) => setError(e instanceof Error ? e.message : "Export failed."))}>
          Download all medicines (CSV)
        </button>
      </div>
    </>
  );
}
