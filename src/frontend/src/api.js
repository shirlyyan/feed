async function request(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) {
    let message = `请求失败 (${response.status})`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") {
        message = body.detail;
      } else if (body.detail) {
        message = JSON.stringify(body.detail);
      }
    } catch {
      // 响应不是 JSON 时保留默认错误
    }
    throw new Error(message);
  }
  if (response.status === 204) return null;
  return response.json();
}

export const api = {
  checkUpload: (payload) =>
    request("/api/uploads/check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  completeUpload: (uploadId, parts) =>
    request(`/api/uploads/${uploadId}/complete`, {
      method: "POST",
      headers: parts ? { "Content-Type": "application/json" } : undefined,
      body: parts ? JSON.stringify({ parts }) : undefined,
    }),

  presignPart: (uploadId, partNumber) =>
    request(`/api/uploads/${uploadId}/parts/${partNumber}/presign`, {
      method: "POST",
    }),

  getVideo: (videoId) => request(`/api/videos/${videoId}`),

  getFeed: ({ cursor, limit = 5 }) => {
    const params = new URLSearchParams({ limit: String(limit) });
    if (cursor) params.set("cursor", cursor);
    return request(`/api/feed?${params.toString()}`);
  },

  recordPlay: (videoId) =>
    request(`/api/videos/${videoId}/play`, { method: "POST" }),
};
