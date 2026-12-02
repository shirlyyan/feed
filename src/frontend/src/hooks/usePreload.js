import { useEffect, useRef, useState } from "react";

import { LRU } from "../lib/lru";
import { pickPlaybackUrl } from "../lib/playback";
import { prefetchInitialRange } from "../lib/preload";

const LOOKAHEAD = 2;
const CACHE_SIZE = 3;

/**
 * 只预加载后面 2 条的起播字节段。
 * activeIndex 变化（滑动）时先 abort 上一轮，再为新的下一条做准备。
 */
export function usePreload(items, activeIndex) {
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

    const controllers = [];
    const targets = items.slice(activeIndex + 1, activeIndex + 1 + LOOKAHEAD);

    for (const item of targets) {
      const url = pickPlaybackUrl(item);
      if (!url || cacheRef.current.has(url)) continue;

      const controller = new AbortController();
      controllers.push(controller);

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

      prefetchInitialRange(url, controller.signal)
        .then((result) => {
          if (controller.signal.aborted) return;
          cacheRef.current.set(url, result);
          if (mountedRef.current) {
            setStats({
              cached: cacheRef.current.size,
              cancelled: cancelledRef.current,
              bytes: cacheRef.current.bytes,
            });
          }
        })
        .catch((error) => {
          // 预加载失败不影响正常播放
          if (error.name !== "AbortError") {
            console.warn("preload failed", url, error);
          }
        });
    }

    return () => {
      controllers.forEach((controller) => controller.abort());
    };
  }, [activeIndex, items]);

  return stats;
}
