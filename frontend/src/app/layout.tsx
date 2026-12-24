import type { Metadata, Viewport } from "next";
import { Shell } from "@/components/Shell";
import "./globals.css";

export const metadata: Metadata = { robots: { index: false }, referrer: "no-referrer", formatDetection: { telephone: false } };
export const viewport: Viewport = { width: "device-width", initialScale: 1 };

// Runs before the first paint so that a saved dark theme does not flash white.
const theme = `try{var t=localStorage.getItem("library.theme")}catch(e){}document.documentElement.dataset.theme=t==="dark"||t==="light"?t:matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"`;

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body>
        <script dangerouslySetInnerHTML={{ __html: theme }} />
        <noscript>This page needs JavaScript. यो पृष्ठ चलाउन JavaScript चाहिन्छ।</noscript>
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
