import ErrorPageLayout from "@/components/errorPages/ErrorPageLayout";
import Text from "@/refresh-components/texts/Text";
import { Text as DisplayText } from "@opal/components";
import { SvgAlertCircle } from "@opal/icons";

export default function Error() {
  return (
    <ErrorPageLayout>
      <div className="flex flex-row items-center gap-2">
        <DisplayText as="p" font="display" color="text-05">
          We encountered an issue
        </DisplayText>
        <SvgAlertCircle className="w-6 h-6 stroke-text-04" />
      </div>

      <Text as="p" text03>
        It seems there was a problem loading your application settings. This
        could be due to a configuration issue or incomplete setup.
      </Text>

      <Text as="p" text03>
        If you&apos;re an admin, please review your configuration steps. If
        you&apos;re a user, please contact your admin for assistance.
      </Text>
    </ErrorPageLayout>
  );
}
