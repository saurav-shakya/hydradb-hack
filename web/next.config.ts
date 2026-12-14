import type { NextConfig } from "next";

// The browser calls /api/*; Next forwards it to the Wirepath API, so no CORS setup is needed.
const api = process.env.WIREPATH_API_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  output: "standalone", // the Docker image runs .next/standalone/server.js
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
};

export default nextConfig;
