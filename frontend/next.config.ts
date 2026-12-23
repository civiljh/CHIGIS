import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";

// 개발 서버에서만 백엔드(FastAPI)로 전달한다. 운영 빌드는 정적 내보내기라 rewrites를 쓸 수 없다.
const BACKEND_ORIGIN = "http://127.0.0.1:8000";

export default function createConfig(phase: string): NextConfig {
  const common: NextConfig = {
    reactStrictMode: true,
    trailingSlash: true,
    images: { unoptimized: true },
  };

  if (phase === PHASE_DEVELOPMENT_SERVER) {
    return {
      ...common,
      // trailingSlash 때문에 /api/v1/health 가 /api/v1/health/ 로 리디렉션되면 백엔드와 어긋난다.
      skipTrailingSlashRedirect: true,
      // /mnt/c 에서는 파일 변경 알림이 오지 않아 폴링으로 감지한다.
      watchOptions: { pollIntervalMs: 1000 },
      async rewrites() {
        return [
          { source: "/api/:path*", destination: `${BACKEND_ORIGIN}/api/:path*` },
          { source: "/tiles/:path*", destination: `${BACKEND_ORIGIN}/tiles/:path*` },
        ];
      },
    };
  }

  return { ...common, output: "export" };
}
