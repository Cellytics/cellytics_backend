/**
 * ROOT LAYOUT
 * 
 * This wraps the ENTIRE app.
 * Every page you visit goes through this layout.
 * 
 * Here we:
 * 1. Set up global styles (Tailwind)
 * 2. Initialize the AuthProvider
 * 3. Configure fonts and metadata
 */

import type { Metadata, Viewport } from 'next';
import { AuthProvider } from '@/context/AuthContext';
import './globals.css';

export const metadata: Metadata = {
  title: 'Cellytics',
  description: 'Cell reports and dashboards for the zone.',
  manifest: '/manifest.webmanifest',
  icons: { icon: '/icons/icon-192.png', apple: '/icons/apple-touch-icon.png' },
  appleWebApp: { capable: true, title: 'Cellytics', statusBarStyle: 'default' },
};

export const viewport: Viewport = {
  themeColor: '#10295B',
  width: 'device-width',
  initialScale: 1,
  viewportFit: 'cover',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="bg-gray-50">
        {/* AuthProvider wraps everything so all pages have access to auth context */}
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
