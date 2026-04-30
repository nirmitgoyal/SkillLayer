import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "SkillLayer",
  description: "Turn company knowledge into AI-ready skills.",
};

export default function RootLayout(props: { children: React.ReactNode }): React.ReactElement {
  return (
    <html lang="en">
      <body>{props.children}</body>
    </html>
  );
}
