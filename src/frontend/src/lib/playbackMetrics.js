/**
 * 播放流畅度埋点：加载耗时、首帧时间（TTFF）、卡顿次数与时长。
 * 结果挂在 window.__feedPlayback，供演示和 Playwright 弱网测试读取。
 */
export const playbackState = {
  videos: {},
  totals: { stalls: 0, stallMs: 0 },
};

if (typeof window !== "undefined") {
  window.__feedPlayback = playbackState;
}

function entry(videoId) {
  const key = String(videoId);
  if (!playbackState.videos[key]) {
    playbackState.videos[key] = {
      loadMs: null,
      ttffMs: null,
      stalls: 0,
      stallMs: 0,
    };
  }
  return playbackState.videos[key];
}

/** 当前项开始请求播放时调用，TTFF 从这里起算。 */
export function markPlayRequest(videoId) {
  const record = entry(videoId);
  record.playRequestedAt = performance.now();
}

export function trackVideo(video, videoId) {
  if (!video) return () => {};

  const record = entry(videoId);
  const mountedAt = performance.now();
  let waitingAt = null;
  let hasPlayed = false;

  const onLoadedData = () => {
    if (record.loadMs == null) {
      record.loadMs = Math.round(performance.now() - mountedAt);
    }
  };

  const onPlaying = () => {
    hasPlayed = true;
    if (record.ttffMs == null && record.playRequestedAt != null) {
      record.ttffMs = Math.round(performance.now() - record.playRequestedAt);
    }
    if (waitingAt != null) {
      const stallMs = performance.now() - waitingAt;
      // 只统计恢复播放后超过 100ms 的真实卡顿
      if (stallMs >= 100) {
        record.stalls += 1;
        record.stallMs = Math.round(record.stallMs + stallMs);
        playbackState.totals.stalls += 1;
        playbackState.totals.stallMs = Math.round(
          playbackState.totals.stallMs + stallMs
        );
      }
      waitingAt = null;
    }
  };

  const onWaiting = () => {
    // 首次起播前的等待计入 TTFF，暂停/切走时的 seek 不算卡顿
    if (!hasPlayed || video.paused) return;
    if (waitingAt == null) waitingAt = performance.now();
  };

  // 切走或暂停时丢弃未闭环的卡顿计时，避免下次播放被算成一次长卡顿
  const onPause = () => {
    waitingAt = null;
  };

  const onError = () => {
    record.error = video.error?.message ?? "media error";
  };

  video.addEventListener("loadeddata", onLoadedData);
  video.addEventListener("playing", onPlaying);
  video.addEventListener("waiting", onWaiting);
  video.addEventListener("pause", onPause);
  video.addEventListener("error", onError);

  return () => {
    video.removeEventListener("loadeddata", onLoadedData);
    video.removeEventListener("playing", onPlaying);
    video.removeEventListener("waiting", onWaiting);
    video.removeEventListener("pause", onPause);
    video.removeEventListener("error", onError);
  };
}
