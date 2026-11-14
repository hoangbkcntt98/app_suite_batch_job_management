import type { Metadata } from "next";
import "./base.css";

export const metadata: Metadata = {
  title: "Batch Job Management",
  description: "Schedule jobs and monitor their runs.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
