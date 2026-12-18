import type { Metadata, Viewport } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "MedScan — প্রেসক্রিপশন স্ক্যানার",
  description: "প্রেসক্রিপশনের ছবি তুলুন, ওষুধের নাম ও কোম্পানি দেখুন।",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="bn">
      <body>
        <header className="topbar">
          <Link href="/" className="logo">
            <span aria-hidden>💊</span> MedScan
          </Link>
        </header>
        <main className="container">{children}</main>
        <footer className="footer">
          <span>MedScan · ডেমো সংস্করণ</span>
          <Link href="/admin">Admin</Link>
        </footer>
      </body>
    </html>
  );
}
