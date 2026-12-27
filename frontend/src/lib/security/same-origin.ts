import type { NextRequest } from "next/server";

/**
 * Validate browser-originated state changes against a server-configured public
 * origin. Do not derive the trusted origin from request.nextUrl: in a
 * container/reverse-proxy deployment it can describe the internal Next.js
 * listener rather than the browser-visible application URL.
 *
 * WEB_PUBLIC_ORIGIN must be set to the canonical browser-facing origin.
 * Missing, malformed, opaque ("null"), and cross-origin values fail closed.
 */
export function isSameOriginRequest(request: NextRequest): boolean {
  const requestOrigin = request.headers.get("origin");
  const configuredOrigin = process.env.WEB_PUBLIC_ORIGIN;

  if (!requestOrigin || !configuredOrigin) {
    return false;
  }

  try {
    return new URL(requestOrigin).origin === new URL(configuredOrigin).origin;
  } catch {
    return false;
  }
}
