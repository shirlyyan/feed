import { useEffect, useRef, useState } from "react";

import { api } from "../api";
import { pickPlaybackUrl } from "../lib/playback";

export function VideoSlide({ item, active, muted }) {
  const videoRef = useRef(null);
  const progressRef = useRef(null);
  const playedRef = useRef(false);
  const scrubbingRef = useRef(false);
  const toastTimer = useRef(null);

  const [progress, setProgress] = useState(0);
  const [currentTime, setCurrentTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [liked, setLiked] = useState(false);
  const [saved, setSaved] = useState(false);
  const [likeCount, setLikeCount] = useState(item.play_count ?? 0);
  const [toast, setToast] = useState("");

  const url = pickPlaybackUrl(item);
  const durationSeconds = (item.duration_ms ?? 0) / 1000;
  const formatTime = (value) => {
    if (!Number.isFinite(value) || value < 0) return "0:00";
    const minutes = Math.floor(value / 60);
    const secs = Math.floor(value % 60);
    return `${minutes}:${String(secs).padStart(2, "0")}`;
  };

  // 同步播放状态、进度与播放结束后的重播兜底
  useEffect(() => {
    const video = videoRef.current;
    if (!video) return undefined;

    const handleTime = () => {
      if (video.duration > 0) {
        setProgress(Math.min(100, (video.currentTime / video.duration) * 100));
        setCurrentTime(video.currentTime);
      }
    };
    const handlePlay = () => setPlaying(true);
    const handlePause = () => setPlaying(false);
    const handleEnded = () => {
      // 部分 MP4 封装下 loop 不一定生效，这里统一兜底重播
      video.currentTime = 0;
      video.play().catch(() => {});
    };

    video.addEventListener("timeupdate", handleTime);
    video.addEventListener("play", handlePlay);
    video.addEventListener("pause", handlePause);
    video.addEventListener("ended", handleEnded);

    return () => {
      video.removeEventListener("timeupdate", handleTime);
      video.removeEventListener("play", handlePlay);
      video.removeEventListener("pause", handlePause);
      video.removeEventListener("ended", handleEnded);
    };
  }, [item.id]);

  useEffect(() => () => clearTimeout(toastTimer.current), []);

  useEffect(() => {
    const video = videoRef.current;

    if (!active) {
      playedRef.current = false;
      setPlaying(false);
      setProgress(0);
      setCurrentTime(0);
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

  const showToast = (message) => {
    setToast(message);
    clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToast(""), 1500);
  };

  const toggleLike = () => {
    const next = !liked;
    setLiked(next);
    setLikeCount((count) => Math.max(0, count + (next ? 1 : -1)));
  };

  const toggleSave = () => {
    const next = !saved;
    setSaved(next);
    showToast(next ? "已收藏" : "已取消收藏");
  };

  const handleShare = async () => {
    const shareUrl = url ? `${window.location.origin}${url}` : window.location.href;
    try {
      if (navigator.share) {
        await navigator.share({ title: item.title, url: shareUrl });
      } else {
        await navigator.clipboard.writeText(shareUrl);
        showToast("链接已复制");
      }
    } catch {
      // 用户取消分享或剪贴板不可用时静默处理
    }
  };

  const seekFromEvent = (event) => {
    const video = videoRef.current;
    const track = progressRef.current;
    if (!video || !track) return;
    if (!Number.isFinite(video.duration) || video.duration <= 0) return;

    const rect = track.getBoundingClientRect();
    const ratio = Math.min(
      1,
      Math.max(0, (event.clientX - rect.left) / rect.width)
    );
    video.currentTime = ratio * video.duration;
    setProgress(ratio * 100);
    setCurrentTime(video.currentTime);
  };

  const handlePointerDown = (event) => {
    event.stopPropagation();
    scrubbingRef.current = true;
    event.currentTarget.setPointerCapture?.(event.pointerId);
    seekFromEvent(event);
  };

  const handlePointerMove = (event) => {
    if (!scrubbingRef.current) return;
    event.stopPropagation();
    seekFromEvent(event);
  };

  const handlePointerUp = (event) => {
    scrubbingRef.current = false;
    event.stopPropagation();
    if (event.currentTarget.hasPointerCapture?.(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
  };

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
      {toast && <div className="slide-toast">{toast}</div>}

      <div className="action-rail">
        <div className="action-avatar">F</div>

        <button
          className={`action-btn ${liked ? "is-active" : ""}`}
          type="button"
          aria-label={liked ? "取消点赞" : "点赞"}
          onClick={toggleLike}
        >
          <span className="action-icon">{liked ? "❤️" : "🤍"}</span>
          <span className="action-label">{likeCount}</span>
        </button>

        <button
          className="action-btn"
          type="button"
          aria-label="评论"
          onClick={() => showToast("评论功能待接入")}
        >
          <span className="action-icon">💬</span>
          <span className="action-label">0</span>
        </button>

        <button
          className={`action-btn ${saved ? "is-active" : ""}`}
          type="button"
          aria-label={saved ? "取消收藏" : "收藏"}
          onClick={toggleSave}
        >
          <span className="action-icon">{saved ? "🔖" : "📑"}</span>
          <span className="action-label">收藏</span>
        </button>

        <button
          className="action-btn"
          type="button"
          aria-label="分享"
          onClick={handleShare}
        >
          <span className="action-icon">↗</span>
          <span className="action-label">分享</span>
        </button>

        <div className="action-disc" aria-hidden="true">
          ♫
        </div>
      </div>

      <div className="slide-meta">
        <h2>@feed</h2>
        <p className="slide-caption">{item.title}</p>
        <p className="slide-meta-sub">
          {item.play_count} 次播放 · {Math.round(durationSeconds)} 秒 · 点击画面暂停/播放
        </p>
        <p className="slide-music">♫ 原声 · {item.title}</p>
      </div>

      <div
        className="progress-hit"
        ref={progressRef}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
      >
        <div className="slide-progress">
          <div style={{ width: `${progress}%` }} />
        </div>
      </div>

      <div className="slide-time">
        <span>{formatTime(currentTime)}</span>
        <span>{formatTime(durationSeconds)}</span>
      </div>
    </section>
  );
}
