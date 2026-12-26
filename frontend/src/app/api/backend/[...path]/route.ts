import { NextRequest, NextResponse } from "next/server";

const API_BASE = (process.env.ENTERPRISERAG_API_INTERNAL_URL ?? "http://localhost:8000/api/v1").replace(/\/+$/, "");
const COOKIE_NAME = "enterprise_rag_session";

type RouteContext = { params: Promise<{ path: string[] }> };

async function proxyRequest(request: NextRequest, context: RouteContext) {
  const method = request.method.toUpperCase();
  if (method !== "GET" && method !== "HEAD") {
    const origin = request.headers.get("origin");
    if (origin !== request.nextUrl.origin) {
      return NextResponse.json({ detail: "Cross-origin request rejected" }, { status: 403 });
    }
  }

  const token = request.cookies.get(COOKIE_NAME)?.value;
  if (!token) {
    return NextResponse.json({ detail: "Authentication required" }, { status: 401 });
  }

  const { path } = await context.params;
  if (path.some((segment) => segment === "." || segment === ".." || segment.includes("/") || segment.includes(String.fromCharCode(92)))) {
    return NextResponse.json({ detail: "Invalid API path" }, { status: 400 });
  }
  const contentLength = Number(request.headers.get("content-length") ?? 0);
  if (contentLength > 12 * 1024 * 1024) {
    return NextResponse.json({ detail: "Request exceeds the BFF size limit" }, { status: 413 });
  }
  const encodedPath = path.map((segment) => encodeURIComponent(segment)).join("/");
  const target = `${API_BASE}/${encodedPath}${request.nextUrl.search}`;
  const body = method === "GET" || method === "HEAD" ? undefined : await request.arrayBuffer();
  if (body && body.byteLength > 12 * 1024 * 1024) {
    return NextResponse.json({ detail: "Request exceeds the BFF size limit" }, { status: 413 });
  }
  const headers = new Headers();
  const contentType = request.headers.get("content-type");
  if (contentType) headers.set("Content-Type", contentType);
  const requestId = request.headers.get("x-request-id");
  if (requestId) headers.set("X-Request-ID", requestId);
  headers.set("Authorization", `Bearer ${token}`);

  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method,
      headers,
      body,
      cache: "no-store",
    });
  } catch {
    return NextResponse.json({ detail: "API service is unavailable" }, { status: 503 });
  }

  const responseHeaders = new Headers();
  for (const name of [
    "content-type",
    "content-disposition",
    "cache-control",
    "x-content-type-options",
    "content-security-policy",
    "x-request-id",
  ]) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }
  return new NextResponse(upstream.body, {
    status: upstream.status,
    headers: responseHeaders,
  });
}

export const GET = proxyRequest;
export const POST = proxyRequest;
export const PATCH = proxyRequest;
export const DELETE = proxyRequest;
