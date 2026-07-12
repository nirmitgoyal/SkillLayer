"use client";

import { useState } from "react";
import useSWR, { mutate } from "swr";
import * as SettingsLayouts from "@/layouts/settings-layouts";
import { Button, Tag, Text } from "@opal/components";
import { SvgPlusCircle } from "@opal/icons";
import { errorHandlingFetcher } from "@/lib/fetcher";
import { toast } from "@/hooks/useToast";
import {
  Company,
  CompanyStatus,
  InviteEmailStatus,
  COMPANIES_URL,
  resendInvite,
  retryCompany,
} from "./lib";
import InviteCompanyModal from "./InviteCompanyModal";
import DeleteCompanyModal from "./DeleteCompanyModal";
import { OPERATOR_ROUTES } from "@/lib/operator-routes";

// Tag colors map to opal TagColor values.
const STATUS_COLOR: Record<CompanyStatus, "blue" | "green" | "amber"> = {
  provisioning: "blue",
  active: "green",
  failed: "amber",
};

const EMAIL_STATUS: Record<
  InviteEmailStatus,
  { label: string; color: "green" | "blue" | "gray" | "amber" }
> = {
  sent: { label: "Sent", color: "green" },
  pending: { label: "Pending", color: "blue" },
  not_configured: { label: "Email off", color: "gray" },
  failed: { label: "Failed", color: "amber" },
};

function CompaniesTable({
  companies,
  onDelete,
}: {
  companies: Company[];
  onDelete: (company: Company) => void;
}) {
  const onResend = async (tenantId: string) => {
    try {
      await resendInvite(tenantId);
      toast.success("Invite re-sent.");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Resend failed.");
    } finally {
      mutate(COMPANIES_URL);
    }
  };

  const onRetry = async (tenantId: string) => {
    try {
      await retryCompany(tenantId);
      toast.success("Retry started.");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Retry failed.");
    } finally {
      mutate(COMPANIES_URL);
    }
  };

  return (
    <table className="w-full text-left text-sm">
      <thead className="text-text-03">
        <tr>
          <th className="py-2 pr-4">Company</th>
          <th className="py-2 pr-4">Admin email</th>
          <th className="py-2 pr-4">Status</th>
          <th className="py-2 pr-4">Invite email</th>
          <th className="py-2 pr-4">Signed up</th>
          <th className="py-2 pr-4">Seats</th>
          <th className="py-2 pr-4">Created</th>
          <th className="py-2" />
        </tr>
      </thead>
      <tbody>
        {companies.map((c) => (
          <tr key={c.tenant_id} className="border-t border-border-01">
            <td className="py-2 pr-4">{c.company_name}</td>
            <td className="py-2 pr-4">{c.admin_email}</td>
            <td className="py-2 pr-4">
              <Tag title={c.status} color={STATUS_COLOR[c.status]} />
            </td>
            <td className="py-2 pr-4">
              <div className="flex flex-col gap-1">
                <Tag
                  title={EMAIL_STATUS[c.invite_email_status].label}
                  color={EMAIL_STATUS[c.invite_email_status].color}
                />
                {c.invite_email_status === "failed" && c.invite_email_error && (
                  <Text font="secondary-body" color="text-03">
                    {c.invite_email_error}
                  </Text>
                )}
              </div>
            </td>
            <td className="py-2 pr-4">
              {/* Signed up = at least one active user in the tenant. seat_count
                  counts active users only; pending invites don't count. */}
              {(c.seat_count ?? 0) > 0 ? (
                <Tag title="Yes" color="green" />
              ) : (
                <Tag title="No" color="gray" />
              )}
            </td>
            <td className="py-2 pr-4">{c.seat_count ?? "—"}</td>
            <td className="py-2 pr-4">
              {new Date(c.created_at).toLocaleDateString()}
            </td>
            <td className="py-2">
              <div className="flex gap-2">
                {c.status === "active" && (
                  <Button
                    prominence="secondary"
                    onClick={() => onResend(c.tenant_id)}
                  >
                    Resend
                  </Button>
                )}
                {c.status === "failed" && (
                  <Button
                    prominence="secondary"
                    onClick={() => onRetry(c.tenant_id)}
                  >
                    Retry
                  </Button>
                )}
                <Button
                  variant="danger"
                  prominence="secondary"
                  onClick={() => onDelete(c)}
                >
                  Delete
                </Button>
              </div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Main() {
  const [modalOpen, setModalOpen] = useState(false);
  const [toDelete, setToDelete] = useState<Company | null>(null);
  const { data: companies } = useSWR<Company[]>(
    COMPANIES_URL,
    errorHandlingFetcher,
    {
      refreshInterval: (data) =>
        data?.some((c) => c.status === "provisioning") ? 2000 : 0,
    }
  );
  const rows = companies ?? [];

  return (
    <>
      <div className="mb-4 flex justify-end">
        <Button icon={SvgPlusCircle} onClick={() => setModalOpen(true)}>
          Invite company
        </Button>
      </div>
      {rows.length === 0 ? (
        <Text>No companies yet. Invite one to get started.</Text>
      ) : (
        <CompaniesTable companies={rows} onDelete={setToDelete} />
      )}
      <InviteCompanyModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
      />
      <DeleteCompanyModal
        company={toDelete}
        onClose={() => setToDelete(null)}
      />
    </>
  );
}

export default function Page() {
  const route = OPERATOR_ROUTES.COMPANIES;
  return (
    <SettingsLayouts.Root>
      <SettingsLayouts.Header title={route.title} icon={route.icon} divider />
      <SettingsLayouts.Body>
        <Main />
      </SettingsLayouts.Body>
    </SettingsLayouts.Root>
  );
}
