import { useEffect, useRef, useState } from "react";

import { LRU } from "../lib/lru";
import { pickPlaybackUrl } from "../lib/playback";
import { prefetchInitialRange } from "../lib/preload";

const LOOKAHEAD = 2;
const CACHE_SIZE = 3;
// 下一条由 video 自己的 preload="auto" 负责，这里跳过它，避免重复下载
const SKIP_NEXT = 1;

/**
 * 只预加载后面第 2、3 条的起播字节段，低优先级串行执行。
 * activeIndex 变化（滑动）时先 abort 上一轮，再为新的队列做准备。
 * enabled=false 时不发起预取，避免和当前视频抢带宽。
 */
export function usePreload(items, activeIndex, enabled = true) {
  const cacheRef = useRef(new LRU(CACHE_SIZE));
  const cancelledRef = useRef(0);
  const mountedRef = useRef(true);
  const [stats, setStats] = useState({ cached: 0, cancelled: 0, bytes: 0 });

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    setStats({
      cached: cacheRef.current.size,
      cancelled: cancelledRef.current,
      bytes: cacheRef.current.bytes,
    });

    if (!enabled) return undefined;

    const controller = new AbortController();
    controller.signal.addEventListener(
      "abort",
      () => {
        cancelledRef.current += 1;
        if (mountedRef.current) {
          setStats((prev) => ({ ...prev, cancelled: cancelledRef.current }));
        }
      },
      { once: true }
    );

    const targets = items.slice(
      activeIndex + 1 + SKIP_NEXT,
      activeIndex + 1 + SKIP_NEXT + LOOKAHEAD
    );

    const run = async () => {
      for (const item of targets) {
        if (controller.signal.aborted) return;
        const url = pickPlaybackUrl(item);
        if (!url || cacheRef.current.has(url)) continue;

        try {
          const result = await prefetchInitialRange(url, controller.signal);
          if (controller.signal.aborted) return;
          cacheRef.current.set(url, result);
          if (mountedRef.current) {
            setStats({
              cached: cacheRef.current.size,
              cancelled: cancelledRef.current,
              bytes: cacheRef.current.bytes,
            });
          }
        } catch (error) {
          // 预加载失败不影响正常播放
          if (error.name !== "AbortError") {
            console.warn("preload failed", url, error);
          }
        }
      }
    };
    run();

    return () => controller.abort();
  }, [activeIndex, items, enabled]);

  return stats;
}
