import { NextRequest, NextResponse } from "next/server";

const backendBase =
  process.env.BACKEND_INTERNAL_URL ||
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  "http://localhost:8000";

/**
 * POST /api/admin/ingestion-runs/[runId]/retry
 *
 * Proxies to the backend POST /api/admin/ingestion-runs/{run_id}/retry
 * with server-side JTA_ADMIN_TOKEN injection.
 *
 * This route is required because the frontend SourceControlCard.tsx calls
 * this endpoint directly, and the backend requires an admin token that
 * must not be exposed to the browser.
 */
export async function POST(
  _req: NextRequest,
  { params }: { params: { runId: string } },
) {
  const token = process.env.JTA_ADMIN_TOKEN;
  if (!token) {
    return NextResponse.json({ error: "Admin not configured" }, { status: 503 });
  }

  const upstream = await fetch(
    `${backendBase}/api/admin/ingestion-runs/${params.runId}/retry`,
    {
      method: "POST",
      headers: {
        "x-jta-admin-token": token,
        "Content-Type": "application/json",
      },
      cache: "no-store",
    },
  );

  const body = await upstream.json().catch(() => ({}));
  return NextResponse.json(body, { status: upstream.status });
}
