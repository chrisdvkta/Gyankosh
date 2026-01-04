import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";
import { Providers } from "@/components/providers";
import { Header } from "@/components/layout/Header";
import { Footer } from "@/components/layout/Footer";

const geistSans = localFont({
  src: "./fonts/GeistVF.woff",
  variable: "--font-geist-sans",
  weight: "100 900",
});
const geistMono = localFont({
  src: "./fonts/GeistMonoVF.woff",
  variable: "--font-geist-mono",
  weight: "100 900",
});

export const metadata: Metadata = {
  title: "CS ResearchAI | AI-Powered Research Paper Discovery",
  description:
    "Discover, understand, and explore Computer Science research papers with AI-powered semantic search, intelligent Q&A, and automatic summarization.",
  keywords: [
    "computer science",
    "research papers",
    "AI search",
    "academic search",
    "arXiv",
    "machine learning",
    "semantic search",
  ],
  authors: [{ name: "CS ResearchAI Team" }],
  openGraph: {
    title: "CS ResearchAI | AI-Powered Research Paper Discovery",
    description:
      "Discover, understand, and explore Computer Science research papers with AI-powered semantic search, intelligent Q&A, and automatic summarization.",
    type: "website",
    locale: "en_US",
  },
  twitter: {
    card: "summary_large_image",
    title: "CS ResearchAI | AI-Powered Research Paper Discovery",
    description:
      "Discover, understand, and explore Computer Science research papers with AI-powered semantic search.",
  },
  robots: {
    index: true,
    follow: true,
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body
        className={`${geistSans.variable} ${geistMono.variable} font-sans antialiased min-h-screen flex flex-col`}
      >
        <Providers>
          <Header />
          <main className="flex-1 pt-16">{children}</main>
          <Footer />
        </Providers>
      </body>
    </html>
  );
}
