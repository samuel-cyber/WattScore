import type { Metadata, Viewport } from "next";
import { IBM_Plex_Sans, Source_Serif_4 } from "next/font/google";
import { Toaster } from "sonner";
import "./globals.css";

const sans = IBM_Plex_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-sans",
  display: "swap",
});
const serif = Source_Serif_4({
  subsets: ["latin"],
  style: ["normal", "italic"],
  variable: "--font-serif",
  display: "swap",
});

export const metadata: Metadata = {
  title: "WattScore · Measure the diesel you can't see",
  description:
    "WattScore calibrates a business's own generator, flags fuel drift, ranks the cheapest fixes and shows how much clean-energy finance the savings can carry.",
};

export const viewport: Viewport = { themeColor: "#10163A" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-NG" className={`${sans.variable} ${serif.variable}`}>
      <body className="min-h-screen">
        {children}
        <Toaster
          position="bottom-right"
          toastOptions={{
            className: "font-sans !rounded-[3px] !border-line !bg-surface !text-ink !shadow-none",
          }}
        />
      </body>
    </html>
  );
}
