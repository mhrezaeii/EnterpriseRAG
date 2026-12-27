import { NextRequest, NextResponse } from "next/server";
import { isSameOriginRequest } from "@/lib/security/same-origin";

export async function POST(request: NextRequest) {
  if (!isSameOriginRequest(request)) {
    return NextResponse.json({ detail: "Cross-origin request rejected" }, { status: 403 });
  }
  const response = NextResponse.json({ status: "signed_out" });
  response.cookies.set("enterprise_rag_session", "", {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: 0,
  });
  return response;
}
