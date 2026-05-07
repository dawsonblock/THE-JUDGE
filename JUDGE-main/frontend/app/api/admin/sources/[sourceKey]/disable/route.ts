import { NextRequest, NextResponse } from "next/server";

const backendBase =
  process.env.BACKEND_INTERNAL_URL ||
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  "http://localhost:8000";

export async function POST(
  req: NextRequest,
  { params }: { params: { sourceKey: string } },
) {
  const authHeader = req.headers.get("authorization");
  const token = process.env.JTA_ADMIN_TOKEN;
  const hasBearer = Boolean(authHeader?.startsWith("Bearer "));
  const hasLegacyToken = Boolean(token);
  const headers: HeadersInit = authHeader?.startsWith("Bearer ")
    ? { authorization: authHeader }
    : token
      ? { "x-jta-admin-token": token }
      : {};
  if (!hasBearer && !hasLegacyToken) {
    return NextResponse.json(
      { error: "Admin auth not configured (Bearer JWT or server admin token required)" },
      { status: 503 },
    );
  }
  const upstream = await fetch(
    `${backendBase}/api/admin/sources/${params.sourceKey}/disable`,
    {
      method: "POST",
      headers,
      cache: "no-store",
    },
  );
  const body = await upstream.json();
  return NextResponse.json(body, { status: upstream.status });
}
