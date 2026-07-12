import { Callout } from "@/components/ui/callout";
import { SvgAlertTriangle } from "@opal/icons";

export function ErrorCallout({
  errorTitle,
  errorMsg,
}: {
  errorTitle?: string;
  errorMsg?: string;
}) {
  return (
    <div>
      <Callout
        className="mt-4"
        title={errorTitle || "Page not found"}
        icon={<SvgAlertTriangle className="h-5 w-5 stroke-status-error-05" />}
        type="danger"
      >
        {errorMsg}
      </Callout>
    </div>
  );
}
