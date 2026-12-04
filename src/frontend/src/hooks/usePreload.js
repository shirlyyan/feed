import { useCallback, useEffect, useRef, useState } from "react";

import { LRU } from "../lib/lru";
import { pickPlaybackUrl } from "../lib/playback";
import { prefetchInitialRange } from "../lib/preload";

const LOOKAHEAD = 2;
const CACHE_SIZE = 3;
// 下一条由 video 自己的 preload="auto" 负责，这里跳过它，避免重复下载
const SKIP_NEXT = 1;

const EMPTY_STATS = {
  cached: 0,
  bytes: 0,
  started: 0,
  completed: 0,
  aborted: 0,
  failed: 0,
  skipped: 0,
};

/**
 * 预加载后面第 2、3 条的起播字节段。
 *
 * 取消策略：
 * - 只有 activeIndex / items 变化或组件卸载时 abort 本轮在途请求；
 * - 缓冲门控只决定“是否继续开始下一段”，不中断已经发出的请求；
 * - aborted 只在真实 fetch 被中断时 +1，不统计 effect 重建次数。
 */
export function usePreload(items, activeIndex, enabled = true) {
  const cacheRef = useRef(new LRU(CACHE_SIZE));
  const statsRef = useRef({ ...EMPTY_STATS });
  const targetsRef = useRef([]);
  const indexRef = useRef(0);
  const controllerRef = useRef(null);
  const generationRef = useRef(0);
  const enabledRef = useRef(enabled);
  const runningRef = useRef(false);
  const pendingRef = useRef(false);
  const mountedRef = useRef(true);

  const [stats, setStats] = useState({ ...EMPTY_STATS });

  const publish = useCallback(() => {
    if (!mountedRef.current) return;
    const cache = cacheRef.current;
    const counters = statsRef.current;
    setStats({
      cached: cache.size,
      bytes: cache.bytes,
      started: counters.started,
      completed: counters.completed,
      aborted: counters.aborted,
      failed: counters.failed,
      skipped: counters.skipped,
    });
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const run = useCallback(
    async (generation) => {
      if (runningRef.current) {
        // 当前轮次还在跑，等它结束后再按最新 generation 重跑
        pendingRef.current = true;
        return;
      }

      runningRef.current = true;
      try {
        while (generation === generationRef.current) {
          const controller = controllerRef.current;
          if (!controller || controller.signal.aborted) return;

          // 门控关闭：暂停“开始下一段”，已经发出的请求不取消
          if (!enabledRef.current) return;
          if (indexRef.current >= targetsRef.current.length) return;

          const item = targetsRef.current[indexRef.current];
          indexRef.current += 1;
          const url = pickPlaybackUrl(item);

          if (!url || cacheRef.current.has(url)) {
            statsRef.current.skipped += 1;
            continue;
          }

          statsRef.current.started += 1;
          publish();

          try {
            const result = await prefetchInitialRange(url, controller.signal);
            if (
              generation !== generationRef.current ||
              controller.signal.aborted
            ) {
              return;
            }
            cacheRef.current.set(url, result);
            statsRef.current.completed += 1;
          } catch (error) {
            if (error.name === "AbortError") {
              // 只有真实中断了在途请求才计数
              statsRef.current.aborted += 1;
              publish();
              return;
            }
            statsRef.current.failed += 1;
          } finally {
            publish();
          }
        }
      } finally {
        runningRef.current = false;
        if (pendingRef.current) {
          pendingRef.current = false;
          run(generationRef.current);
        }
      }
    },
    [publish]
  );

  // 门控恢复时继续未完成的预取；关闭时只暂停，不 abort
  useEffect(() => {
    enabledRef.current = enabled;
    if (enabled) {
      run(generationRef.current);
    }
  }, [enabled, run]);

  // 当前视频变化/组件卸载时才更换 controller，并中断上一轮在途请求
  useEffect(() => {
    generationRef.current += 1;
    const generation = generationRef.current;

    targetsRef.current = items.slice(
      activeIndex + 1 + SKIP_NEXT,
      activeIndex + 1 + SKIP_NEXT + LOOKAHEAD
    );
    indexRef.current = 0;

    const controller = new AbortController();
    controllerRef.current = controller;
    publish();
    run(generation);

    return () => {
      controller.abort();
      if (controllerRef.current === controller) {
        controllerRef.current = null;
      }
    };
  }, [activeIndex, items, publish, run]);

  return stats;
}
