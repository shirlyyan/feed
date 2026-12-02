/**
 * 计算整文件 SHA-256。
 *
 * 演示版：一次读入内存后交给 Web Crypto，代码最简单。
 * 生产：大文件应改为流式增量哈希（如 hash-wasm），避免内存峰值。
 */
export async function sha256File(file) {
  const buffer = await file.arrayBuffer();
  const digest = await crypto.subtle.digest("SHA-256", buffer);
  return Array.from(new Uint8Array(digest))
    .map((byte) => byte.toString(16).padStart(2, "0"))
    .join("");
}
