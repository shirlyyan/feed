import { useEffect, useRef, useState } from "react";

import { api } from "../api";
import { pickPlaybackUrl } from "../lib/playback";
import {
  markPlayRequest,
  recordEvent,
  recordPlayError,
  trackVideo,
} from "../lib/playbackMetrics";

export function VideoSlide({
  item,
  active,
  muted,
  distance,
  mountWindow,
  isNext,
  preloadNext,
  onBufferHealth,
  onAutoplayBlocked,
}) {
  const videoRef = useRef(null);
  const mounted = distance <= mountWindow;
  const progressRef = useRef(null);
  const progressFillRef = useRef(null);
  const timeCurrentRef = useRef(null);
  const playedRef = useRef(false);
  const scrubbingRef = useRef(false);
  const toastTimer = useRef(null);
  const warmedUpRef = useRef(false);

  const [playing, setPlaying] = useState(false);
  const [started, setStarted] = useState(false);
  const [playError, setPlayError] = useState(null);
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

  // 进度与时间直接改 DOM，避免 timeupdate 每秒多次触发整卡重渲染
  const renderProgress = (percent, seconds) => {
    if (progressFillRef.current) {
      progressFillRef.current.style.width = `${percent}%`;
    }
    if (timeCurrentRef.current) {
      timeCurrentRef.current.textContent = formatTime(seconds);
    }
  };

  // 播放失败时记录原因；有声音被拦截就先静音重试，仍失败再显示“点击播放”
  const safePlay = () => {
    const video = videoRef.current;
    if (!video) return;
    markPlayRequest(item.id);
    video.play().catch((error) => {
      recordPlayError(item.id, error);

      if (error.name === "NotAllowedError" && !video.muted) {
        recordEvent("autoplay-muted-retry", item.id);
        video.muted = true;
        onAutoplayBlocked?.();
        showToast("已自动静音播放");
        video.play().catch((retryError) => {
          recordPlayError(item.id, retryError);
          setPlayError(retryError);
        });
        return;
      }

      setPlayError(error);
    });
  };

  // 只有挂载了 video 的 slide 才需要绑定播放事件
  useEffect(() => {
    if (!mounted) return undefined;
    return trackVideo(videoRef.current, item.id);
  }, [item.id, mounted]);

  // iOS Safari 基本忽略 preload，下一条需要显式 load 才会提前下载
  useEffect(() => {
    if (!isNext || !preloadNext) return;
    const video = videoRef.current;
    if (!video || warmedUpRef.current) return;
    warmedUpRef.current = true;
    if (video.readyState === 0) {
      video.load();
    }
  }, [isNext, preloadNext]);

  // 同步播放状态、进度与播放结束后的重播兜底
  useEffect(() => {
    const video = videoRef.current;
    if (!video) return undefined;

    const handleTime = () => {
      if (video.duration > 0) {
        renderProgress(
          Math.min(100, (video.currentTime / video.duration) * 100),
          video.currentTime
        );
      }
    };
    const handlePlay = () => {
      setPlaying(true);
      setStarted(true);
      setPlayError(null);
    };
    const handlePause = () => setPlaying(false);
    const handleEnded = () => {
      // 部分 MP4 封装下 loop 不一定生效，这里统一兜底重播
      video.currentTime = 0;
      safePlay();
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
  }, [item.id, mounted]);

  useEffect(() => () => clearTimeout(toastTimer.current), []);

  // 只监控当前视频的缓冲健康度：够 3 秒才允许预热下一条，避免抢带宽
  useEffect(() => {
    if (!active || !onBufferHealth) return undefined;
    const video = videoRef.current;
    if (!video) return undefined;

    let healthy = false;
    const bufferedAhead = () => {
      const { buffered, currentTime } = video;
      for (let i = 0; i < buffered.length; i += 1) {
        if (currentTime >= buffered.start(i) - 0.5 &&
            currentTime <= buffered.end(i)) {
          return buffered.end(i) - currentTime;
        }
      }
      return 0;
    };

    const update = () => {
      const ahead = bufferedAhead();
      const duration = Number.isFinite(video.duration) ? video.duration : 0;
      const high = Math.min(2, Math.max(1, duration * 0.4));
      const low = Math.min(0.6, duration * 0.2);
      if (!healthy && ahead >= high) {
        healthy = true;
        onBufferHealth(true);
      } else if (healthy && ahead < low) {
        healthy = false;
        onBufferHealth(false);
      }
    };

    const onWaiting = () => {
      healthy = false;
      onBufferHealth(false);
    };

    video.addEventListener("playing", update);
    video.addEventListener("timeupdate", update);
    video.addEventListener("progress", update);
    video.addEventListener("waiting", onWaiting);
    update();

    return () => {
      video.removeEventListener("playing", update);
      video.removeEventListener("timeupdate", update);
      video.removeEventListener("progress", update);
      video.removeEventListener("waiting", onWaiting);
      onBufferHealth(false);
    };
  }, [active, item.id, onBufferHealth]);

  useEffect(() => {
    const video = videoRef.current;

    if (!active) {
      playedRef.current = false;
      setPlaying(false);
      setStarted(false);
      setPlayError(null);
      renderProgress(0, 0);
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

    safePlay();
  }, [active, item.id]);

  // 点击画面：暂停/继续，而不是切声音
  const togglePlay = () => {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) {
      safePlay();
    } else {
      video.pause();
    }
  };

  const handleTapToPlay = () => {
    recordEvent("tap-to-play", item.id);
    setPlayError(null);
    safePlay();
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
    renderProgress(ratio * 100, video.currentTime);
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
      {url && mounted ? (
        <video
          ref={videoRef}
          className="slide-video"
          data-video-id={item.id}
          src={url}
          poster={item.cover_url ?? undefined}
          muted={muted}
          loop
          playsInline
          preload={
            distance === 0 || (isNext && preloadNext) ? "auto" : "metadata"
          }
          onClick={togglePlay}
        />
      ) : url ? (
        // 远处的 slide 不挂载 video，避免并发抢占带宽
        item.cover_url ? (
          <img className="slide-poster" src={item.cover_url} alt="" />
        ) : (
          <div className="slide-poster" />
        )
      ) : (
        <div className="slide-error">该视频没有可用档位</div>
      )}

      {!playing && started && <div className="pause-indicator">▶</div>}
      {active && playError && (
        <button className="tap-to-play" type="button" onClick={handleTapToPlay}>
          点击播放
        </button>
      )}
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
          <div ref={progressFillRef} className="slide-progress-fill" />
        </div>
      </div>

      <div className="slide-time">
        <span ref={timeCurrentRef}>0:00</span>
        <span>{formatTime(durationSeconds)}</span>
      </div>
    </section>
  );
}
