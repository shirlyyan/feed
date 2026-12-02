import { useEffect, useState } from "react";

import { api } from "../api";

const POLL_INTERVAL_MS = 1500;
const MAX_ATTEMPTS = 40;

/** 轮询视频详情，直到 ready / failed 或超时。 */
export function useVideoStatus(videoId) {
  const [video, setVideo] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setVideo(null);
    setError("");
    if (!videoId) return undefined;

    let cancelled = false;
    let timer = null;
    let attempts = 0;

    const poll = async () => {
      attempts += 1;
      try {
        const data = await api.getVideo(videoId);
        if (cancelled) return;
        setVideo(data);

        if (data.status === "ready" || data.status === "failed") return;
        if (attempts >= MAX_ATTEMPTS) {
          setError("转码状态长时间未更新，请确认 Celery worker 已启动");
          return;
        }
        timer = setTimeout(poll, POLL_INTERVAL_MS);
      } catch (err) {
        if (!cancelled) setError(err.message);
      }
    };

    poll();

    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [videoId]);

  return { video, error };
}
