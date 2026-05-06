import { NextRequest, NextResponse } from "next/server";

const backendBase =
  process.env.BACKEND_INTERNAL_URL ||
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  "http://localhost:8000";

/**
 * GET /api/admin/ingestion-runs
 *
 * Proxies to the backend GET /api/admin/ingestion-runs
 * with server-side JTA_ADMIN_TOKEN injection.
 * Forwards all query parameters (source_key, status, limit, skip).
 */
export async function GET(req: NextRequest) {
  const token = process.env.JTA_ADMIN_TOKEN;
  if (!token) {
    return NextResponse.json({ error: "Admin not configured" }, { status: 503 });
  }

  // Forward query parameters
  const searchParams = req.nextUrl.searchParams.toString();
  const url = `${backendBase}/api/admin/ingestion-runs${searchParams ? `?${searchParams}` : ""}`;

  const upstream = await fetch(url, {
    method: "GET",
    headers: { "x-jta-admin-token": token },
    cache: "no-store",
  });

  const body = await upstream.json().catch(() => ({}));
  return NextResponse.json(body, { status: upstream.status });
}
