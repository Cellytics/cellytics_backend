/** @type {import('next').NextConfig} */

const securityHeaders = [
  // The dashboard is never meant to be embedded in another site
  { key: 'X-Frame-Options', value: 'DENY' },
  { key: 'X-Content-Type-Options', value: 'nosniff' },
  { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
  { key: 'Permissions-Policy', value: 'camera=(self), microphone=(), geolocation=()' },
];

// Where /api/* is forwarded. Read at build time.
const backendUrl = (
  process.env.API_BACKEND_URL ||
  process.env.NEXT_PUBLIC_API_URL ||
  'https://cellytics-yvet.onrender.com'
).replace(/\/+$/, '');

const nextConfig = {
  reactStrictMode: true,
  swcMinify: true,
  poweredByHeader: false,
  async headers() {
    return [{ source: '/:path*', headers: securityHeaders }];
  },
  async rewrites() {
    return [{ source: '/api/:path*', destination: `${backendUrl}/api/:path*` }];
  },
};

module.exports = nextConfig;
