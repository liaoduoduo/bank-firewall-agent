/** @type {import('next').NextConfig} */
const backend = process.env.BACKEND_URL || "http://127.0.0.1:8000";

const nextConfig = {
  // 同源代理：浏览器只访问 frontend:3000，/bff/** 由服务端转发到 backend 的 /api/**
  // 用 /bff 前缀避免与 Next 内部 /api 处理冲突
  async rewrites() {
    return [
      {
        source: "/bff/:path*",
        destination: `${backend}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
