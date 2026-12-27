import type { Metadata } from "next";
import type { ReactNode } from "react";
import Shell from "@/components/shell";
import "./globals.css";

export const metadata: Metadata = { title: "FX Macro Intelligence", description: "Fundamental Forex analysis" };

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
