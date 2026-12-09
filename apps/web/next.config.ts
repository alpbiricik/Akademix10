import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  agentRules: false,
  // Keep the long-running dev server isolated from `next build`. A production
  // build replaces `.next`; sharing it with `next dev` can leave Turbopack's
  // in-memory route table pointing at files that no longer exist and return
  // false 404 responses for valid App Router pages.
  distDir: process.env.NODE_ENV === "development" ? ".next-dev" : ".next",
};

export default nextConfig;
