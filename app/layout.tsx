import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Hyper-Local Valuation Engine",
  description: "No-key real estate valuation and rent yield forecasting demo.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="font-sans antialiased">{children}</body>
    </html>
  );
}
