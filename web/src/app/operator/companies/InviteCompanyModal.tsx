"use client";

import { Formik, Form, Field, ErrorMessage } from "formik";
import * as Yup from "yup";
import { mutate } from "swr";
import Modal from "@/refresh-components/Modal";
import { Button } from "@opal/components";
import { toast } from "@/hooks/useToast";
import { inviteCompany, COMPANIES_URL } from "./lib";

interface Props {
  open: boolean;
  onClose: () => void;
}

const inviteSchema = Yup.object({
  company_name: Yup.string().trim().required("Company name is required"),
  admin_email: Yup.string()
    .email("Enter a valid email")
    .required("Admin email is required"),
});

const inputClass =
  "w-full rounded-md border border-border-01 bg-background-tint-00 px-3 py-2";

export default function InviteCompanyModal({ open, onClose }: Props) {
  return (
    <Modal open={open} onOpenChange={(o) => !o && onClose()}>
      <Modal.Content width="md" height="fit">
        <Modal.Header title="Invite company" onClose={onClose} />
        <Modal.Body>
          <Formik
            initialValues={{ company_name: "", admin_email: "" }}
            validationSchema={inviteSchema}
            onSubmit={async (values, { setSubmitting }) => {
              try {
                await inviteCompany(
                  values.company_name.trim(),
                  values.admin_email.trim()
                );
                // Provisioning runs in the background; the row starts in
                // PROVISIONING and the table polls until it flips ACTIVE/FAILED.
                toast.success(
                  "Company invited — provisioning in the background."
                );
                onClose();
              } catch (e) {
                toast.error(
                  e instanceof Error && e.message
                    ? e.message
                    : "Couldn't start the invite — please try again."
                );
              } finally {
                mutate(COMPANIES_URL);
                setSubmitting(false);
              }
            }}
          >
            {({ isSubmitting }) => (
              <Form className="flex flex-col gap-4 w-full">
                <label className="flex flex-col gap-1">
                  <span>Company name</span>
                  <Field name="company_name" className={inputClass} />
                  <ErrorMessage
                    name="company_name"
                    component="div"
                    className="text-theme-red-05 text-sm"
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span>Admin email</span>
                  <Field
                    name="admin_email"
                    type="email"
                    className={inputClass}
                  />
                  <ErrorMessage
                    name="admin_email"
                    component="div"
                    className="text-theme-red-05 text-sm"
                  />
                </label>
                <div className="flex justify-end gap-2">
                  <Button
                    prominence="secondary"
                    type="button"
                    onClick={onClose}
                  >
                    Cancel
                  </Button>
                  <Button
                    prominence="primary"
                    type="submit"
                    disabled={isSubmitting}
                  >
                    {isSubmitting ? "Provisioning…" : "Invite"}
                  </Button>
                </div>
              </Form>
            )}
          </Formik>
        </Modal.Body>
      </Modal.Content>
    </Modal>
  );
}
