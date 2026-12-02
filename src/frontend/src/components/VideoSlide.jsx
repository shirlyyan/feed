import { useEffect, useRef, useState } from "react";

import { api } from "../api";
import { pickPlaybackUrl } from "../lib/playback";

export function VideoSlide({ item, active, muted }) {
  const videoRef = useRef(null);
  const playedRef = useRef(false);
  const [progress, setProgress] = useState(0);
  const [playing, setPlaying] = useState(false);

  // 同步播放器状态与底部进度条
  useEffect(() => {
    const video = videoRef.current;
    if (!video) return undefined;

    const handleTime = () => {
      if (video.duration > 0) {
        setProgress(Math.min(100, (video.currentTime / video.duration) * 100));
      }
    };
    const handlePlay = () => setPlaying(true);
    const handlePause = () => setPlaying(false);

    video.addEventListener("timeupdate", handleTime);
    video.addEventListener("play", handlePlay);
    video.addEventListener("pause", handlePause);

    return () => {
      video.removeEventListener("timeupdate", handleTime);
      video.removeEventListener("play", handlePlay);
      video.removeEventListener("pause", handlePause);
    };
  }, [item.id]);

  useEffect(() => {
    const video = videoRef.current;

    if (!active) {
      playedRef.current = false;
      setPlaying(false);
      setProgress(0);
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

  // 点击画面：暂停/继续，而不是切声音
  const togglePlay = () => {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) {
      video.play().catch(() => {});
    } else {
      video.pause();
    }
  };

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
          onClick={togglePlay}
        />
      ) : (
        <div className="slide-error">该视频没有可用档位</div>
      )}

      {!playing && <div className="pause-indicator">▶</div>}

      <div className="slide-meta">
        <h2>{item.title}</h2>
        <p>
          {item.play_count} 次播放 · {seconds} 秒 · 点击画面暂停/播放
        </p>
      </div>

      <div className="slide-progress">
        <div style={{ width: `${progress}%` }} />
      </div>
    </section>
  );
}
