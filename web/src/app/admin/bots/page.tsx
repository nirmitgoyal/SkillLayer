"use client";

import { ErrorCallout } from "@/components/ErrorCallout";
import { ThreeDotsLoader } from "@/components/Loading";
import { InstantSSRAutoRefresh } from "@/components/SSRAutoRefresh";
import { SlackBotTable } from "./SlackBotTable";
import { useSlackBots } from "./[bot-id]/hooks";
import * as SettingsLayouts from "@/layouts/settings-layouts";
import { ADMIN_ROUTES } from "@/lib/admin-routes";
import { Button } from "@opal/components";
import { SvgPlusCircle } from "@opal/icons";
import { getDisplayProductName } from "@/lib/brand";
import { useSettingsContext } from "@/providers/SettingsProvider";

const route = ADMIN_ROUTES.SLACK_BOTS;

function Main() {
  const settings = useSettingsContext();
  const productName = getDisplayProductName(settings.enterpriseSettings);
  const {
    data: slackBots,
    isLoading: isSlackBotsLoading,
    error: slackBotsError,
  } = useSlackBots();

  if (isSlackBotsLoading) {
    return <ThreeDotsLoader />;
  }

  if (slackBotsError || !slackBots) {
    const errorMsg =
      slackBotsError?.info?.message ||
      slackBotsError?.info?.detail ||
      "An unknown error occurred";

    return (
      <ErrorCallout errorTitle="Error loading apps" errorMsg={`${errorMsg}`} />
    );
  }

  return (
    <div className="mb-8">
      <p className="mb-2 text-sm text-muted-foreground">
        Setup Slack bots that connect to {productName}. Once setup, you will be
        able to ask questions to {productName} directly from Slack.
        Additionally, you can:
      </p>

      <div className="mb-2">
        <ul className="list-disc mt-2 ml-4 text-sm text-muted-foreground">
          <li>
            Setup {productName} Bot to automatically answer questions in certain
            channels.
          </li>
          <li>
            Choose which document sets {productName} Bot should answer from,
            depending on the channel the question is being asked.
          </li>
          <li>
            Directly message {productName} Bot to search just as you would in
            the web UI.
          </li>
        </ul>
      </div>

      <p className="mb-6 text-sm text-muted-foreground">
        Set up a Slack app and connect it to {productName} to get started!
      </p>

      <Button
        icon={SvgPlusCircle}
        prominence="secondary"
        href="/admin/bots/new"
      >
        New Slack Bot
      </Button>

      <SlackBotTable slackBots={slackBots} />
    </div>
  );
}

export default function Page() {
  return (
    <SettingsLayouts.Root>
      <SettingsLayouts.Header icon={route.icon} title={route.title} divider />
      <SettingsLayouts.Body>
        <InstantSSRAutoRefresh />
        <Main />
      </SettingsLayouts.Body>
    </SettingsLayouts.Root>
  );
}
