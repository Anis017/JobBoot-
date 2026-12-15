import type { Metadata } from "next";
import "./globals.css";
import { LangProvider } from "@/lib/i18n";

const siteUrl = process.env.NEXT_PUBLIC_SITE_URL || "http://localhost:3000";

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title: "JobBoot SaaS — Smart Job Discovery & Auto-Apply",
  description: "Multi-source job matching, AI tailoring, and Chrome Extension autofill.",
  openGraph: {
    title: "JobBoot — Postulez moins. Décrochez plus.",
    description: "Multi-source job matching, AI tailoring, and Chrome Extension autofill.",
    type: "website",
    locale: "fr_FR",
    siteName: "JobBoot",
  },
  twitter: {
    card: "summary",
    title: "JobBoot SaaS — Smart Job Discovery & Auto-Apply",
    description: "Multi-source job matching, AI tailoring, and Chrome Extension autofill.",
  },
  robots: { index: true, follow: true },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr">
      <body>
        <LangProvider>{children}</LangProvider>
      </body>
    </html>
  );
}
