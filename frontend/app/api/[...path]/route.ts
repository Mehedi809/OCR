import type { NextRequest } from "next/server";

// The browser only ever talks to this site. This route forwards /api/* to the Django service.
// BACKEND_URL is read at request time, so it can be changed in the host's settings without a rebuild.
export const dynamic = "force-dynamic";

const backendUrl = () => (process.env.BACKEND_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");

async function proxy(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  const target = `${backendUrl()}/api/${path.join("/")}${req.nextUrl.search}`;

  const headers = new Headers(req.headers);
  headers.delete("host");
  headers.delete("connection");

  const hasBody = req.method !== "GET" && req.method !== "HEAD";
  try {
    const res = await fetch(target, {
      method: req.method,
      headers,
      body: hasBody ? req.body : undefined,
      // @ts-expect-error `duplex` is required by Node to stream a request body
      duplex: "half",
      redirect: "manual",
      // A sleeping free-tier server can need a minute to wake up
      signal: AbortSignal.timeout(110_000),
    });
    const out = new Headers(res.headers);
    out.delete("content-encoding"); // fetch already decoded the body
    out.delete("content-length");
    out.delete("transfer-encoding");
    return new Response(res.body, { status: res.status, statusText: res.statusText, headers: out });
  } catch {
    return Response.json({ detail: "The server is not reachable right now. Please try again in a minute." }, { status: 502 });
  }
}

export { proxy as GET, proxy as POST, proxy as PUT, proxy as PATCH, proxy as DELETE };
