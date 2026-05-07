export function buildAdminAuthHeaders(req: Request): {
  headers: HeadersInit;
  configured: boolean;
} {
  const authHeader = req.headers.get("authorization");
  const hasBearer = Boolean(authHeader?.startsWith("Bearer "));
  if (hasBearer && authHeader) {
    return {
      headers: { authorization: authHeader },
      configured: true,
    };
  }

  const token = process.env.JTA_ADMIN_TOKEN;
  if (token) {
    return {
      headers: { "x-jta-admin-token": token },
      configured: true,
    };
  }

  return { headers: {}, configured: false };
}
