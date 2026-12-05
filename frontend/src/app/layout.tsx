import type { Metadata } from "next";
import "./globals.css";
import { ProfileProvider } from "@/components/ProfileContext";
import { AppShell } from "@/components/AppShell";

export const metadata: Metadata = {
  title: "FounderReach — Indian Startup Research & Outreach",
  description:
    "Evidence-backed Indian startup founder discovery, honest contact verification, explainable matching, and safe cold-email testing.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="font-sans">
        <ProfileProvider>
          <AppShell>{children}</AppShell>
        </ProfileProvider>
      </body>
    </html>
  );
}
