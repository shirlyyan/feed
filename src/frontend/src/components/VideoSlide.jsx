import { useEffect, useRef } from "react";

import { api } from "../api";
import { pickPlaybackUrl } from "../lib/playback";

export function VideoSlide({ item, active, muted, onToggleMute }) {
  const videoRef = useRef(null);
  const playedRef = useRef(false);

  useEffect(() => {
    const video = videoRef.current;

    if (!active) {
      playedRef.current = false;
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
          onClick={onToggleMute}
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
    </section>
  );
}
