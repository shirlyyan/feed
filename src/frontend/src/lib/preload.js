/**
 * 预加载视频起播字节段：只拉前 256 KB，而不是整个文件。
 * 请求带 Range，服务端返回 206；响应可被浏览器缓存复用。
 */
export const PRELOAD_BYTES = 256 * 1024;

export async function prefetchInitialRange(url, signal) {
  const response = await fetch(url, {
    headers: { Range: `bytes=0-${PRELOAD_BYTES - 1}` },
    signal,
    // 低优先级：不抢当前视频和下一条的带宽
    priority: "low",
  });

  if (response.status !== 206 && !response.ok) {
    throw new Error(`预加载失败 (${response.status})`);
  }

  const blob = await response.blob();
  return {
    blob,
    contentRange: response.headers.get("Content-Range"),
  };
}
