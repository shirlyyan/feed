/**
 * 在 Web Worker 中流式计算整文件 SHA-256。
 * 内存只与单块大小有关，不随文件大小增长。
 */
export function hashFile(file, { onProgress, signal, chunkSize } = {}) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("hash aborted", "AbortError"));
      return;
    }

    const worker = new Worker(new URL("./hash.worker.js", import.meta.url), {
      type: "module",
    });

    let settled = false;

    const cleanup = () => {
      signal?.removeEventListener("abort", handleAbort);
      worker.terminate();
    };

    const finish = (callback, value) => {
      if (settled) return;
      settled = true;
      cleanup();
      callback(value);
    };

    const handleAbort = () => {
      worker.postMessage({ type: "abort" });
      finish(reject, new DOMException("hash aborted", "AbortError"));
    };

    worker.onmessage = (event) => {
      const message = event.data || {};
      if (message.type === "progress") {
        onProgress?.(message.loaded, message.total);
      } else if (message.type === "done") {
        finish(resolve, message.hash);
      } else if (message.type === "error") {
        finish(reject, new Error(message.message || "hash worker failed"));
      }
    };

    worker.onerror = (event) => {
      finish(reject, new Error(event.message || "hash worker error"));
    };

    if (signal) {
      signal.addEventListener("abort", handleAbort, { once: true });
    }

    worker.postMessage({ type: "hash", file, chunkSize });
  });
}
