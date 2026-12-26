import { NextRequest, NextResponse } from "next/server";

const API_BASE = (process.env.ENTERPRISERAG_API_INTERNAL_URL ?? "http://localhost:8000/api/v1").replace(/\\/+$/, "");

export async function GET(request: NextRequest) {
  const token = request.cookies.get("enterprise_rag_session")?.value;
  if (!token) return NextResponse.json({ authenticated: false }, { status: 401 });

  let upstream: Response;
  try {
    upstream = await fetch(`${API_BASE}/members`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
  } catch {
    return NextResponse.json({ detail: "Authentication service is unavailable" }, { status: 503 });
  }

  if (upstream.ok) return NextResponse.json({ authenticated: true });
  if (upstream.status >= 500) {
    return NextResponse.json({ detail: "Authentication service is unavailable" }, { status: 503 });
  }

  const response = NextResponse.json({ authenticated: false }, { status: 401 });
  response.cookies.set("enterprise_rag_session", "", {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: 0,
  });
  return response;
}
