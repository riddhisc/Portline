import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import { Providers } from "./providers";
import { Nav } from "@/components/Nav";
import { Footer } from "@/components/Footer";
import { Tour } from "@/components/Tour";
import { AuthGate } from "@/components/AuthGate";

export const metadata: Metadata = {
  title: "Portline",
  description: "Road logistics and fleet execution: shipments, trucks, drivers and proof of delivery.",
  icons: { icon: "/brand/favicon.svg" },
};

/** Applies the saved theme before first paint so there is no flash. Uses the same key as the current app. */
const THEME_INIT = `try{var t=localStorage.getItem('pl-theme');if(!t)t=matchMedia('(prefers-color-scheme: light)').matches?'light':'dark';document.documentElement.dataset.theme=t}catch(e){document.documentElement.dataset.theme='dark'}`;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" data-theme="dark" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT }} />
        {/* eslint-disable-next-line @next/next/no-sync-scripts */}
        <script src="/config.js" />
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="" />
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap"
        />
      </head>
      <body>
        <Providers>
          <Nav />
          <main className="mx-auto min-w-0 max-w-wrap overflow-x-clip px-[clamp(16px,2.4vw,32px)] pt-10"><AuthGate>{children}</AuthGate></main>
          <Footer />
          <Tour />
        </Providers>
      </body>
    </html>
  );
}
