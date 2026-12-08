import type { NextConfig } from 'next';

/**
 * El front habla con FastAPI por el mismo origen: /api/* se reescribe hacia la API (sin CORS en el navegador).
 * El WebSocket va directo a la API (NEXT_PUBLIC_WS_URL), porque los rewrites de Next no hacen upgrade de WS.
 */
const API_URL = process.env.API_URL ?? 'http://localhost:8000';

const config: NextConfig = {
  output: 'standalone',
  reactStrictMode: true,
  async rewrites() {
    return [{ source: '/api/:path*', destination: `${API_URL}/api/:path*` }];
  },
};

export default config;
