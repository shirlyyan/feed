/**
 * 为 CDN origin 注入预连接，提前完成 DNS / TCP / TLS。
 * 同源（local 模式走 Vite 代理）无需处理。
 */
const connectedOrigins = new Set();

export function ensurePreconnect(url) {
  if (!url || typeof document === "undefined") return;

  let origin;
  try {
    origin = new URL(url, window.location.href).origin;
  } catch {
    return;
  }

  if (origin === window.location.origin || connectedOrigins.has(origin)) return;
  if (document.querySelector(`link[rel="preconnect"][href="${origin}"]`)) {
    connectedOrigins.add(origin);
    return;
  }
  connectedOrigins.add(origin);

  for (const rel of ["preconnect", "dns-prefetch"]) {
    const link = document.createElement("link");
    link.rel = rel;
    link.href = origin;
    document.head.appendChild(link);
  }
}
