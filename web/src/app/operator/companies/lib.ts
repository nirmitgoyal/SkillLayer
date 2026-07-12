export type CompanyStatus = "provisioning" | "active" | "failed";

export type InviteEmailStatus =
  | "pending"
  | "sent"
  | "failed"
  | "not_configured";

export interface Company {
  tenant_id: string;
  company_name: string;
  admin_email: string;
  status: CompanyStatus;
  invite_email_status: InviteEmailStatus;
  invite_email_error: string | null;
  seat_count: number | null;
  created_by: string;
  created_at: string;
  updated_at: string;
}

export const COMPANIES_URL = "/api/operator/companies";

async function postJson<T>(url: string, body?: unknown): Promise<T> {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const payload = await res.json().catch(() => ({}));
    throw new Error(payload?.detail || "Request failed");
  }
  return res.json();
}

export function inviteCompany(
  companyName: string,
  adminEmail: string
): Promise<Company> {
  return postJson<Company>(`${COMPANIES_URL}/invite`, {
    company_name: companyName,
    admin_email: adminEmail,
  });
}

export function resendInvite(tenantId: string): Promise<Company> {
  return postJson<Company>(`${COMPANIES_URL}/${tenantId}/resend-invite`);
}

export function retryCompany(tenantId: string): Promise<Company> {
  return postJson<Company>(`${COMPANIES_URL}/${tenantId}/retry`);
}

export async function deleteCompany(tenantId: string): Promise<void> {
  const res = await fetch(`${COMPANIES_URL}/${tenantId}`, { method: "DELETE" });
  if (!res.ok) {
    const payload = await res.json().catch(() => ({}));
    throw new Error(payload?.detail || "Delete failed");
  }
}
