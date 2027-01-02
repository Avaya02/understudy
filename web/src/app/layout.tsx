import type { Metadata } from "next";
import { Geist, Geist_Mono, Jersey_15 } from "next/font/google";
import "./globals.css";

const geist = Geist({ variable: "--font-geist", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });
const jersey = Jersey_15({ variable: "--font-jersey", weight: "400", subsets: ["latin"] });

const title = "Swapdown: find out when a cheaper model can do the job";
const description = "Swapdown tests cheaper models on your app’s own LLM calls, and tells you when one can take over.";

export const metadata: Metadata = {
  metadataBase: new URL("https://swapdown.avayasharma.com"),
  title,
  description,
  openGraph: { title, description, type: "website", siteName: "Swapdown" },
  twitter: { card: "summary_large_image" },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${geist.variable} ${geistMono.variable} ${jersey.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col font-sans">{children}</body>
    </html>
  );
}
