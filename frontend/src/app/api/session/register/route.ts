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

  try {
    const upstream = await fetch(`${API_BASE}/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    const result = await upstream.json().catch(() => ({}));
    return NextResponse.json(result, { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "Registration service is unavailable" }, { status: 503 });
  }
}
