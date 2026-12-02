import { useEffect, useRef, useState } from "react";

import { api } from "../api";
import { pickPlaybackUrl } from "../lib/playback";

export function VideoSlide({ item, active }) {
  const videoRef = useRef(null);
  const playedRef = useRef(false);
  const [muted, setMuted] = useState(true);

  useEffect(() => {
    const video = videoRef.current;

    if (!active) {
      playedRef.current = false;
      setMuted(true);
      if (video) {
        video.pause();
        video.currentTime = 0;
      }
      return;
    }

    if (!playedRef.current) {
      playedRef.current = true;
      // 进入可见区域计一次播放；失败不阻塞播放
      api.recordPlay(item.id).catch(() => {});
    }

    video?.play().catch(() => {});
  }, [active, item.id]);

  const url = pickPlaybackUrl(item);
  const seconds = Math.round((item.duration_ms ?? 0) / 1000);

  return (
    <section className="slide">
      {url ? (
        <video
          ref={videoRef}
          className="slide-video"
          src={url}
          poster={item.cover_url ?? undefined}
          muted={muted}
          loop
          playsInline
          preload={active ? "auto" : "metadata"}
          onClick={() => setMuted((value) => !value)}
        />
      ) : (
        <div className="slide-error">该视频没有可用档位</div>
      )}

      <div className="slide-meta">
        <h2>{item.title}</h2>
        <p>
          {item.play_count} 次播放 · {seconds} 秒 · 点击画面切换声音
        </p>
      </div>

      <button
        className="mute-btn"
        type="button"
        aria-label={muted ? "打开声音" : "静音"}
        onClick={() => setMuted((value) => !value)}
      >
        {muted ? "🔇" : "🔊"}
      </button>
    </section>
  );
}
