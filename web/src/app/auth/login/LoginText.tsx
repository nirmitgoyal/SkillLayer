"use client";

import React, { useContext } from "react";
import { getDisplayProductName } from "@/lib/brand";
import { SettingsContext } from "@/providers/SettingsProvider";
import Text from "@/refresh-components/texts/Text";
import { Text as DisplayText } from "@opal/components";

export default function LoginText() {
  const settings = useContext(SettingsContext);
  const productName = getDisplayProductName(settings?.enterpriseSettings);

  return (
    <div className="w-full flex flex-col ">
      <DisplayText
        as="p"
        font="display"
        color="text-05"
      >{`Welcome to ${productName}`}</DisplayText>
      <Text as="p" text03 mainUiMuted>
        Kill your workflows; Replace them with Skills
      </Text>
    </div>
  );
}
