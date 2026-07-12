"use client";

import { useState } from "react";
import { mutate } from "swr";
import Modal from "@/refresh-components/Modal";
import { Button, Text } from "@opal/components";
import { toast } from "@/hooks/useToast";
import { Company, deleteCompany, COMPANIES_URL } from "./lib";

interface Props {
  company: Company | null;
  onClose: () => void;
}

export default function DeleteCompanyModal({ company, onClose }: Props) {
  const [deleting, setDeleting] = useState(false);

  async function onConfirm() {
    if (!company) return;
    setDeleting(true);
    try {
      await deleteCompany(company.tenant_id);
      toast.success("Company deleted.");
      onClose();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Delete failed.");
    } finally {
      setDeleting(false);
      mutate(COMPANIES_URL);
    }
  }

  return (
    <Modal open={company !== null} onOpenChange={(o) => !o && onClose()}>
      <Modal.Content width="md" height="fit">
        <Modal.Header title="Delete company" onClose={onClose} />
        <Modal.Body>
          <div className="flex flex-col gap-4 w-full">
            <Text font="main-ui-body" color="text-03">
              {`Permanently delete ${company?.company_name ?? ""} (${
                company?.admin_email ?? ""
              })? This drops all of their data and metadata and cannot be undone.`}
            </Text>
            <div className="flex justify-end gap-2">
              <Button prominence="secondary" type="button" onClick={onClose}>
                Cancel
              </Button>
              <Button
                variant="danger"
                prominence="primary"
                type="button"
                onClick={onConfirm}
                disabled={deleting}
              >
                {deleting ? "Deleting…" : "Delete"}
              </Button>
            </div>
          </div>
        </Modal.Body>
      </Modal.Content>
    </Modal>
  );
}
