/**
 * 选播放档位：优先 720p，兼顾清晰度与起播速度；没有就退回最高档。
 * Feed 接口已按码率从高到低返回。
 */
export function pickPlaybackUrl(item) {
  if (!item?.renditions?.length) return null;
  const preferred =
    item.renditions.find((rendition) => rendition.quality === "720p") ??
    item.renditions[0];
  return preferred.url;
}
