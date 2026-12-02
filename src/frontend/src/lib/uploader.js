/**
 * 用 XHR 上传单个分片，才能拿到稳定的上传进度。
 * fetch 目前没有上传进度事件。
 */
export function uploadPart(uploadId, partNumber, blob, onLoaded, signal) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api/uploads/${uploadId}/parts/${partNumber}`);
    xhr.responseType = "json";

    const cleanup = () => {
      if (signal) signal.removeEventListener("abort", onAbort);
    };

    const onAbort = () => {
      xhr.abort();
      cleanup();
      reject(new DOMException("上传已取消", "AbortError"));
    };

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onLoaded(event.loaded);
    };

    xhr.onload = () => {
      cleanup();
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(xhr.response);
      } else {
        reject(new Error(`分片 ${partNumber} 上传失败 (${xhr.status})`));
      }
    };

    xhr.onerror = () => {
      cleanup();
      reject(new Error("分片上传网络错误"));
    };

    if (signal) {
      if (signal.aborted) {
        onAbort();
        return;
      }
      signal.addEventListener("abort", onAbort, { once: true });
    }

    const form = new FormData();
    form.append("file", blob, `part-${partNumber}`);
    xhr.send(form);
  });
}
