import { useEffect, useState } from "react";

/**
 * ?debug=1 时显示的播放诊断面板，用于手机端排查自动播放问题。
 * 只读，不影响正常播放。
 */
export function PlaybackDebug({ activeIndex, items, soundOn }) {
  const [snapshot, setSnapshot] = useState(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    const read = () => {
      const wrap = document.querySelector(
        `.slide-wrap[data-index="${activeIndex}"]`
      );
      const video = wrap?.querySelector("video");
      const id = video?.dataset.videoId ?? items[activeIndex]?.id;
      const record = id ? window.__feedPlayback?.videos?.[id] : undefined;
      const events = (window.__feedPlayback?.events ?? []).slice(-8);

      setSnapshot({
        index: activeIndex + 1,
        total: items.length,
        title: items[activeIndex]?.title ?? "-",
        videoId: id ?? null,
        paused: video?.paused ?? null,
        readyState: video?.readyState ?? null,
        networkState: video?.networkState ?? null,
        currentTime: video ? Number(video.currentTime.toFixed(2)) : null,
        muted: video?.muted ?? null,
        preload: video?.preload ?? null,
        mediaError: video?.error
          ? { code: video.error.code, message: video.error.message }
          : null,
        playError: record?.playError ?? null,
        playAttempts: record?.playAttempts ?? 0,
        playRequestedAt:
          record?.playRequestedAt == null
            ? null
            : Math.round(record.playRequestedAt),
        ttffMs: record?.ttffMs ?? null,
        loadMs: record?.loadMs ?? null,
        stalls: record?.stalls ?? 0,
        soundOn,
        visibility: document.visibilityState,
        userAgent: navigator.userAgent,
        events: events.map((event) => ({
          type: event.type,
          videoId: event.videoId ? String(event.videoId).slice(0, 8) : null,
          at: new Date(event.at).toLocaleTimeString(),
          ...(event.name ? { name: event.name } : {}),
        })),
      });
    };

    read();
    const timer = setInterval(read, 500);
    return () => clearInterval(timer);
  }, [activeIndex, items, soundOn]);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(JSON.stringify(snapshot, null, 2));
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  };

  if (!snapshot) return null;

  return (
    <div className="debug-panel">
      <pre>{JSON.stringify(snapshot, null, 2)}</pre>
      <button type="button" onClick={copy}>
        {copied ? "已复制" : "复制诊断"}
      </button>
    </div>
  );
}
