/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  typescript: { ignoreBuildErrors: true },
  async rewrites() {
    // BACKEND_URL is server-only (not baked into client JS).
    // In Docker: set via environment in docker-compose.
    // In dev: start-dev.sh sets NEXT_PUBLIC_API_URL which is used by api.ts directly.
    const backend = process.env.BACKEND_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
    return [
      {
        source: "/api/:path*",
        destination: `${backend}/api/:path*`,
      },
    ];
  },
};

module.exports = nextConfig;
