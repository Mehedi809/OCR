export type MedicineRef = {
  id: number;
  brand: string;
  generic: string;
  company: string;
  strength: string;
  form: string;
};
export type Medicine = MedicineRef & { created_at: string; updated_at: string };
export type MedicineInput = Omit<MedicineRef, "id">;

export type Match = {
  kind: "brand" | "generic";
  line: string;
  confidence: number;
  medicine: MedicineRef | null; // set for brand matches
  variants: MedicineRef[]; // other rows sharing the same brand name
  generic?: string; // set for generic-name matches
  brands?: MedicineRef[]; // brands that contain that generic
};
export type ScanResult = {
  engine: "ocr" | "llm";
  matches: Match[];
  unmatched: string[];
  raw_lines: string[];
  database_size: number;
  duration_ms: number;
  model?: string; // set for the AI engine
};
/** One engine's outcome inside a "both" scan: a result, or why that engine failed. */
export type EngineOutcome = ScanResult | { engine: "ocr" | "llm"; error: string };
export type BothResult = {
  engine: "both";
  ocr: EngineOutcome;
  llm: EngineOutcome;
  database_size: number;
  duration_ms: number;
};
export type ScanResponse = ScanResult | BothResult;
export type Engine = "ocr" | "llm" | "both";
export type EnginesInfo = { ocr: { enabled: boolean }; llm: { enabled: boolean; model: string; host: string } };
export type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] };
export type ImportResult = { created: number; updated: number; unchanged: number; skipped: number; errors: string[] };
export type Stats = { medicines: number; scans_total: number; scans_7d: number };

const TOKEN_KEY = "medscan_admin_token";
export const AUTH_EXPIRED = "medscan-auth-expired";

export const tokenStore = {
  get(): string | null {
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  },
  set(t: string) {
    try {
      localStorage.setItem(TOKEN_KEY, t);
    } catch {}
  },
  clear() {
    try {
      localStorage.removeItem(TOKEN_KEY);
    } catch {}
  },
};

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

/** Turn the different shapes of Django REST Framework errors into one readable sentence. */
function messageFrom(data: unknown, status: number): string {
  if (data && typeof data === "object") {
    const d = data as Record<string, unknown>;
    if (typeof d.detail === "string") return d.detail;
    const parts: string[] = [];
    for (const [k, v] of Object.entries(d)) {
      const text = Array.isArray(v) ? v.join(" ") : String(v);
      parts.push(k === "non_field_errors" ? text : `${k}: ${text}`);
    }
    if (parts.length) return parts.join(" · ");
  }
  if (status === 413) return "File is too large.";
  if (status === 429) return "Too many requests. Please wait a minute and try again.";
  if (status >= 500) return "Server error. Please try again.";
  return `Request failed (${status}).`;
}

type Opts = { method?: string; json?: unknown; form?: FormData; auth?: boolean; signal?: AbortSignal };

async function raw(path: string, opts: Opts): Promise<Response> {
  const headers: Record<string, string> = {};
  let body: BodyInit | undefined;
  if (opts.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.json);
  } else if (opts.form) {
    body = opts.form; // the browser sets the multipart boundary itself
  }
  if (opts.auth) {
    const t = tokenStore.get();
    if (t) headers["Authorization"] = `Token ${t}`;
  }
  let res: Response;
  try {
    res = await fetch(`/api${path}`, { method: opts.method || (body ? "POST" : "GET"), headers, body, signal: opts.signal });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError("Could not reach the server. Check your internet connection.", 0);
  }
  if (res.status === 401 && opts.auth) {
    tokenStore.clear();
    window.dispatchEvent(new Event(AUTH_EXPIRED));
  }
  return res;
}

export async function request<T>(path: string, opts: Opts = {}): Promise<T> {
  const res = await raw(path, opts);
  let data: unknown = null;
  const text = await res.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null; // e.g. an HTML error page from a proxy
    }
  }
  if (!res.ok) throw new ApiError(messageFrom(data, res.status), res.status);
  return data as T;
}

/** Download the medicine list as a CSV file (needs the auth header, so it cannot be a plain link). */
export async function downloadMedicinesCsv() {
  const res = await raw("/admin/medicines/export", { auth: true });
  if (!res.ok) throw new ApiError("Could not export the list.", res.status);
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = "medicines.csv";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
