import { NextRequest, NextResponse } from "next/server";
import { isSameOriginRequest } from "@/lib/security/same-origin";

const API_BASE = (process.env.ENTERPRISERAG_API_INTERNAL_URL ?? "http://localhost:8000/api/v1").replace(/\/+$/, "");

export async function POST(request: NextRequest) {
  if (!isSameOriginRequest(request)) {
    return NextResponse.json({ detail: "Cross-origin request rejected" }, { status: 403 });
  }

  let payload: unknown;
  try {
    payload = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid JSON request" }, { status: 400 });
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${API_BASE}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
  } catch {
    return NextResponse.json({ detail: "Authentication service is unavailable" }, { status: 503 });
  }

  const result = await upstream.json().catch(() => ({}));
  if (!upstream.ok) return NextResponse.json(result, { status: upstream.status });

  const response = NextResponse.json({ expires_in: result.expires_in });
  response.cookies.set("enterprise_rag_session", result.access_token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: result.expires_in,
  });
  return response;
}
