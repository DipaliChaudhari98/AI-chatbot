import "./globals.css";

export const metadata = {
  title: "ParcelPilot Support Chat",
  description: "AI Support and Action Copilot for ParcelPilot Operations",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
