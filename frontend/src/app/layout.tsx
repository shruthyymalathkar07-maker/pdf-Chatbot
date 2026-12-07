import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Multimodal AI Assistant",
  description:
    "Futuristic multimodal AI assistant for conversations, PDF RAG research, image understanding, image generation, image editing, and voice interaction.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#151419] text-[#F5F4FA] antialiased selection:bg-[#A99AE5]/30 selection:text-[#F5F4FA]">
        {children}
      </body>
    </html>
  );
}
