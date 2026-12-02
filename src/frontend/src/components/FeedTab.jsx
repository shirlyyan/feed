import { useEffect, useRef, useState } from "react";

import { useFeed } from "../hooks/useFeed";
import { usePreload } from "../hooks/usePreload";
import { VideoSlide } from "./VideoSlide";

export function FeedTab({ soundOn, onToggleSound }) {
  const { items, loadMore, loading, error, hasMore } = useFeed(5);
  const [activeIndex, setActiveIndex] = useState(0);
  const containerRef = useRef(null);
  const preload = usePreload(items, activeIndex);

  // 视口中心附近的 slide 视为当前播放项
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return undefined;

    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            setActiveIndex(Number(entry.target.dataset.index));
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
    <div className="feed" ref={containerRef}>
      {items.map((item, index) => (
        <div className="slide-wrap" key={item.id} data-index={index}>
          <VideoSlide
            item={item}
            active={index === activeIndex}
            muted={!soundOn}
            onToggleMute={onToggleSound}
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
        预加载 {preload.cached} 段 · 已取消 {preload.cancelled} 次 ·{" "}
        {(preload.bytes / 1024).toFixed(0)} KB
      </div>
    </div>
  );
}
