"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, request, type Match, type MedicineRef, type ScanResult } from "@/lib/api";
import { shrinkImage } from "@/lib/image";

type Phase = "idle" | "loading" | "done" | "error";

function confidenceInfo(c: number) {
  if (c >= 90) return { cls: "hi", label: "নিশ্চিত" };
  if (c >= 80) return { cls: "mid", label: "সম্ভবত" };
  return { cls: "lo", label: "যাচাই করুন" };
}

function RefLine({ r }: { r: MedicineRef }) {
  return (
    <li>
      <b>{r.brand}</b>
      {r.company && <> — {r.company}</>}
      {(r.strength || r.form) && <span className="mute"> ({[r.strength, r.form].filter(Boolean).join(", ")})</span>}
    </li>
  );
}

function MatchCard({ m }: { m: Match }) {
  const info = confidenceInfo(m.confidence);
  const badge = (
    <span className={`badge ${info.cls}`} title={`মিল: ${m.confidence}%`}>
      {info.label} · {m.confidence}%
    </span>
  );
  if (m.kind === "generic") {
    return (
      <div className="card match generic">
        <div className="match-head">
          <div>
            <span className="tag">জেনেরিক নাম</span>
            <span className="match-brand">{m.generic}</span>
          </div>
          {badge}
        </div>
        <div className="match-generic">প্রেসক্রিপশনে ব্র্যান্ড নয়, ওষুধের জেনেরিক নাম লেখা আছে। এই নামে পাওয়া ব্র্যান্ড:</div>
        <ul>{m.brands?.map((b) => <RefLine key={b.id} r={b} />)}</ul>
        <div className="readas">পড়া হয়েছে: “{m.line}”</div>
      </div>
    );
  }
  const med = m.medicine!;
  return (
    <div className="card match">
      <div className="match-head">
        <div>
          <div className="match-brand">{med.brand}</div>
          {med.generic && <div className="match-generic">{med.generic}</div>}
        </div>
        {badge}
      </div>
      <div className="match-company">🏭 {med.company || <span className="mute">কোম্পানির তথ্য নেই</span>}</div>
      {(med.strength || med.form) && (
        <div className="chips">
          {med.strength && <span className="chip">{med.strength}</span>}
          {med.form && <span className="chip">{med.form}</span>}
        </div>
      )}
      {m.variants.length > 0 && (
        <details>
          <summary>একই নামে আরও {m.variants.length}টি</summary>
          <ul>{m.variants.map((v) => <RefLine key={v.id} r={v} />)}</ul>
        </details>
      )}
      <div className="readas">পড়া হয়েছে: “{m.line}”</div>
    </div>
  );
}

export default function Home() {
  const camRef = useRef<HTMLInputElement>(null);
  const galRef = useRef<HTMLInputElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const [phase, setPhase] = useState<Phase>("idle");
  const [preview, setPreview] = useState<string | null>(null);
  const [result, setResult] = useState<ScanResult | null>(null);
  const [error, setError] = useState("");
  const [slow, setSlow] = useState(false);
  const [over, setOver] = useState(false);

  useEffect(() => {
    if (phase !== "loading") {
      setSlow(false);
      return;
    }
    const t = setTimeout(() => setSlow(true), 7000);
    return () => clearTimeout(t);
  }, [phase]);

  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);

  async function scan(file: File) {
    if (!file.type.startsWith("image/")) {
      setPhase("error");
      setError("শুধু ছবি (JPG, PNG) দিন।");
      return;
    }
    abortRef.current?.abort();
    const ctl = new AbortController();
    abortRef.current = ctl;
    setPreview(URL.createObjectURL(file));
    setResult(null);
    setError("");
    setPhase("loading");
    try {
      const blob = await shrinkImage(file);
      const form = new FormData();
      form.append("image", blob, "prescription.jpg");
      const timer = setTimeout(() => ctl.abort(), 120_000);
      const res = await request<ScanResult>("/scan", { form, signal: ctl.signal });
      clearTimeout(timer);
      setResult(res);
      setPhase("done");
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") {
        if (abortRef.current !== ctl) return; // replaced by a newer scan
        setError("অনেক সময় লাগছে। আবার চেষ্টা করুন।");
      } else {
        setError(e instanceof ApiError ? e.message : "কিছু একটা ভুল হয়েছে। আবার চেষ্টা করুন।");
      }
      setPhase("error");
    }
  }

  function pick(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    e.target.value = ""; // lets the same photo be chosen again
    if (f) scan(f);
  }

  return (
    <>
      <h1>প্রেসক্রিপশন স্ক্যান করুন</h1>
      <p className="lead">ডাক্তারের প্রেসক্রিপশনের ছবি দিন। ওষুধের নাম, জেনেরিক নাম আর কোন কোম্পানির — সব দেখাবে।</p>

      <div className="card">
        <div className="picker">
          <button onClick={() => camRef.current?.click()} disabled={phase === "loading"}>📷 ক্যামেরা দিয়ে তুলুন</button>
          <button className="secondary" onClick={() => galRef.current?.click()} disabled={phase === "loading"}>🖼️ গ্যালারি থেকে বাছুন</button>
        </div>
        <input ref={camRef} type="file" accept="image/*" capture="environment" hidden onChange={pick} />
        <input ref={galRef} type="file" accept="image/*" hidden onChange={pick} />
        <div
          className={`drop${over ? " over" : ""}`}
          onDragOver={(e) => { e.preventDefault(); setOver(true); }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => { e.preventDefault(); setOver(false); const f = e.dataTransfer.files?.[0]; if (f) scan(f); }}
        >
          অথবা এখানে ছবি টেনে এনে ছেড়ে দিন
        </div>
        {preview && <img className="preview" src={preview} alt="আপনার প্রেসক্রিপশন" />}
      </div>

      {phase === "loading" && (
        <div className="card">
          <div className="status" role="status">
            <div className="spinner" />
            <div>
              <b>প্রেসক্রিপশন পড়া হচ্ছে…</b>
              {slow && <div className="mute small">সার্ভার ঘুম থেকে উঠছে, প্রথমবার এক মিনিট পর্যন্ত লাগতে পারে। একটু অপেক্ষা করুন।</div>}
            </div>
          </div>
        </div>
      )}

      {phase === "error" && <div className="error" role="alert">⚠️ {error}</div>}

      {phase === "done" && result && (
        <section aria-live="polite">
          <h2>
            {result.matches.length > 0 ? `${result.matches.length}টি ওষুধ পাওয়া গেছে` : "কোনো ওষুধ চিনতে পারিনি"}
          </h2>
          {result.database_size === 0 && (
            <div className="error">ওষুধের তালিকা এখনো খালি। অ্যাডমিন প্যানেল থেকে ওষুধ যোগ করতে হবে।</div>
          )}
          {result.matches.map((m, i) => <MatchCard key={`${m.kind}-${i}-${m.line}`} m={m} />)}

          {result.matches.length === 0 && result.database_size > 0 && (
            <div className="card">
              <b>ভালো ফল পেতে:</b>
              <ul>
                <li>কাগজ সোজা রেখে, ভালো আলোয় ছবি তুলুন (ছায়া বা ঝলক যেন না পড়ে)</li>
                <li>পুরো প্রেসক্রিপশন ফ্রেমে আনুন, ছবি যেন ঝাপসা না হয়</li>
                <li>হাতের লেখা অস্পষ্ট হলে মেশিন ভুল পড়তে পারে। এ ক্ষেত্রে ফার্মাসিস্টকে জিজ্ঞেস করুন</li>
                <li>ওষুধটি হয়তো আমাদের তালিকায় এখনো নেই</li>
              </ul>
            </div>
          )}

          <details>
            <summary>মেশিন যা পড়েছে (raw text)</summary>
            <pre className="raw">{result.raw_lines.join("\n") || "(কিছু পড়া যায়নি)"}</pre>
          </details>
        </section>
      )}

      <div className="notice">
        ⚠️ <b>সতর্কতা:</b> এটি স্বয়ংক্রিয় পাঠ, ভুল হতে পারে — বিশেষ করে হাতের লেখায়। কোনো ওষুধ খাওয়ার আগে অবশ্যই ডাক্তার বা ফার্মাসিস্টের সাথে নিশ্চিত হয়ে নিন। আপনার ছবি সংরক্ষণ করা হয় না।
      </div>
    </>
  );
}
