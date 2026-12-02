/**
 * 用 XHR 上传单个分片，才能拿到稳定的上传进度。
 * fetch 目前没有上传进度事件。
 */
export function uploadPartToUrl(url, blob, onLoaded, signal) {
  /** R2 预签名直传：PUT 到 R2，返回响应头 ETag。 */
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", url);
    xhr.responseType = "text";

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
        const etag = xhr.getResponseHeader("ETag");
        if (!etag) {
          reject(
            new Error(
              "R2 未返回 ETag，请检查 Bucket CORS 是否 ExposeHeaders: ETag"
            )
          );
          return;
        }
        resolve(etag);
      } else {
        reject(new Error(`R2 分片上传失败 (${xhr.status})`));
      }
    };

    xhr.onerror = () => {
      cleanup();
      reject(new Error("R2 分片上传网络错误"));
    };

    if (signal) {
      if (signal.aborted) {
        onAbort();
        return;
      }
      signal.addEventListener("abort", onAbort, { once: true });
    }

    xhr.send(blob);
  });
}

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
