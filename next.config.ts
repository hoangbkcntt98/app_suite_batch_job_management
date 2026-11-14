import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  basePath: "/batch-job-management",
  outputFileTracingRoot: process.cwd(),
  serverExternalPackages: ["archiver", "pg"],
  experimental: { cpus: 1, webpackMemoryOptimizations: true, webpackBuildWorker: true },
};

export default nextConfig;
