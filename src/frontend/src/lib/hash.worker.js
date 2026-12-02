import { createSHA256 } from "hash-wasm";

const DEFAULT_CHUNK_SIZE = 4 * 1024 * 1024; // 4 MB
let aborted = false;

self.onmessage = async (event) => {
  const data = event.data || {};

  if (data.type === "abort") {
    aborted = true;
    return;
  }
  if (data.type !== "hash") return;

  aborted = false;
  const { file, chunkSize = DEFAULT_CHUNK_SIZE } = data;

  try {
    const hasher = await createSHA256();
    hasher.init();

    let offset = 0;
    while (offset < file.size) {
      if (aborted) return;

      const end = Math.min(offset + chunkSize, file.size);
      const buffer = await file.slice(offset, end).arrayBuffer();
      if (aborted) return;

      hasher.update(new Uint8Array(buffer));
      offset = end;

      // 每块上报一次进度，主线程负责节流展示
      self.postMessage({
        type: "progress",
        loaded: offset,
        total: file.size,
      });
    }

    self.postMessage({ type: "done", hash: hasher.digest("hex") });
  } catch (error) {
    self.postMessage({
      type: "error",
      message: error?.message || String(error),
    });
  }
};
