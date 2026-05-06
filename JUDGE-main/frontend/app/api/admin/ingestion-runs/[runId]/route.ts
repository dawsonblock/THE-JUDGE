import { NextRequest, NextResponse } from "next/server";

const backendBase =
  process.env.BACKEND_INTERNAL_URL ||
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  "http://localhost:8000";

/**
 * GET /api/admin/ingestion-runs/[runId]
 *
 * Proxies to the backend GET /api/admin/ingestion-runs/{run_id}
 * with server-side JTA_ADMIN_TOKEN injection.
 */
export async function GET(
  _req: NextRequest,
  { params }: { params: { runId: string } },
) {
  const token = process.env.JTA_ADMIN_TOKEN;
  if (!token) {
    return NextResponse.json({ error: "Admin not configured" }, { status: 503 });
  }

  const upstream = await fetch(
    `${backendBase}/api/admin/ingestion-runs/${params.runId}`,
    {
      method: "GET",
      headers: { "x-jta-admin-token": token },
      cache: "no-store",
    },
  );

  const body = await upstream.json().catch(() => ({}));
  return NextResponse.json(body, { status: upstream.status });
}
