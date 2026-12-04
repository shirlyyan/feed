import { useCallback, useEffect, useRef, useState } from "react";

import { useFeed } from "../hooks/useFeed";
import { usePreload } from "../hooks/usePreload";
import { ensurePreconnect } from "../lib/cdn";
import { pickPlaybackUrl } from "../lib/playback";
import { recordEvent } from "../lib/playbackMetrics";
import { PlaybackDebug } from "./PlaybackDebug";
import { VideoSlide } from "./VideoSlide";

// 只挂载当前项前后各 2 条视频，避免所有 slide 同时请求媒体
const MOUNT_WINDOW = 2;

export function FeedTab({ soundOn, onToggleSound }) {
  const { items, loadMore, loading, error, hasMore } = useFeed(5);
  const [activeIndex, setActiveIndex] = useState(0);
  // 当前视频缓冲足够后才允许预热下一条，先保证首帧
  const [canPreloadNext, setCanPreloadNext] = useState(false);
  // 用户开始滑动就提前预热，解决快速滑动时下一条还没准备好的问题
  const [navigationIntent, setNavigationIntent] = useState(false);
  const containerRef = useRef(null);
  const intentTimer = useRef(null);
  const preloadEnabled = canPreloadNext || navigationIntent;
  const preload = usePreload(items, activeIndex, preloadEnabled);
  const debugEnabled =
    typeof window !== "undefined" &&
    new URLSearchParams(window.location.search).has("debug");

  const handleBufferHealth = useCallback((healthy) => {
    setCanPreloadNext(healthy);
  }, []);

  // iPhone Safari 拦截有声音的自动播放时，静音重试并关闭全局声音
  const handleAutoplayBlocked = useCallback(() => {
    if (soundOn) onToggleSound();
  }, [soundOn, onToggleSound]);

  const markNavigationIntent = useCallback(() => {
    setNavigationIntent(true);
    clearTimeout(intentTimer.current);
    intentTimer.current = setTimeout(() => setNavigationIntent(false), 1500);
  }, []);

  useEffect(() => () => clearTimeout(intentTimer.current), []);

  // Feed 数据到齐后提前连上 CDN，减少首帧前的握手耗时
  useEffect(() => {
    const first = items[0];
    if (!first) return;
    ensurePreconnect(pickPlaybackUrl(first));
    ensurePreconnect(first.cover_url);
  }, [items]);

  // 视口中心附近的 slide 视为当前播放项
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return undefined;

    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            const index = Number(entry.target.dataset.index);
            setActiveIndex(index);
            recordEvent("active", null, { index });
          }
        }
      },
      { root: container, threshold: 0.6 }
    );

    container
      .querySelectorAll("[data-index]")
      .forEach((node) => observer.observe(node));

    return () => observer.disconnect();
  }, [items.length]);

  // 快到末尾时自动加载下一页
  useEffect(() => {
    if (
      hasMore &&
      !loading &&
      items.length > 0 &&
      activeIndex >= items.length - 2
    ) {
      loadMore();
    }
  }, [activeIndex, hasMore, items.length, loadMore, loading]);

  if (error && items.length === 0) {
    return (
      <div className="feed-empty">
        <p>{error}</p>
        <button type="button" onClick={loadMore}>
          重试
        </button>
      </div>
    );
  }

  if (items.length === 0) {
    return (
      <div className="feed-empty">
        {loading ? "加载中…" : "还没有可播放的视频，先去上传一个吧"}
      </div>
    );
  }

  return (
    <>
    <div
      className="feed"
      ref={containerRef}
      onScroll={markNavigationIntent}
    >
      {items.map((item, index) => (
        <div className="slide-wrap" key={item.id} data-index={index}>
          <VideoSlide
            item={item}
            active={index === activeIndex}
            muted={!soundOn}
            distance={Math.abs(index - activeIndex)}
            mountWindow={MOUNT_WINDOW}
            isNext={index === activeIndex + 1}
            preloadNext={preloadEnabled}
            onBufferHealth={
              index === activeIndex ? handleBufferHealth : undefined
            }
            onAutoplayBlocked={handleAutoplayBlocked}
          />
        </div>
      ))}

      <button
        className="feed-mute"
        type="button"
        aria-label={soundOn ? "静音" : "打开声音"}
        onClick={onToggleSound}
      >
        {soundOn ? "🔊" : "🔇"}
      </button>

      <div className="feed-stats">
        缓存 {preload.cached} 段 · 完成 {preload.completed} · 中断{" "}
        {preload.aborted} · 跳过 {preload.skipped} ·{" "}
        {(preload.bytes / 1024).toFixed(0)} KB
        {preload.failed > 0 ? ` · 失败 ${preload.failed}` : ""}
      </div>
    </div>
    {debugEnabled && (
      <PlaybackDebug activeIndex={activeIndex} items={items} soundOn={soundOn} />
    )}
    </>
  );
}
