import type { NextConfig } from "next";

// On Vercel, vercel.json routes /api/* to the Python service. Locally, Next.js forwards it to uvicorn.
const localApi = process.env.PYTHON_API_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  async rewrites() {
    if (process.env.VERCEL) return [];
    return [{ source: "/api/:path*", destination: `${localApi}/api/:path*` }];
  },
};

export default nextConfig;
