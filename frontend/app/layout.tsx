import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Quadro volo 3D",
  description: "Genera un quadro topografico stampabile in 3D con la rotta di un volo",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="it">
      <body>{children}</body>
    </html>
  );
}
