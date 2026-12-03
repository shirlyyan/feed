/**
 * 选播放档位：按网络、设备内存和屏幕大小选一个合适的 MP4 版本。
 * Feed 接口已按码率从高到低返回，这里只做“封顶”选择：
 * - 弱网 / 省流量：最低档；
 * - 低内存设备：最高 360p；
 * - 手机 / 平板：最高 720p；
 * - 大屏桌面：最高 1080p。
 * 码率切换发生在视频与视频之间，不做同一条流内 ABR。
 */
const LOW_NETWORK = new Set(["slow-2g", "2g", "3g"]);

function qualityCap() {
  const connection = navigator.connection;
  if (connection?.saveData || LOW_NETWORK.has(connection?.effectiveType)) {
    return 360;
  }

  const memory = navigator.deviceMemory ?? 4;
  if (memory <= 2) return 360;
  if (window.innerWidth >= 1024 && memory >= 4) return 1080;
  return 720;
}

const shortSide = (rendition) =>
  Math.min(rendition.width ?? 0, rendition.height ?? 0);

export function pickPlaybackUrl(item) {
  const renditions = item?.renditions;
  if (!renditions?.length) return null;

  const cap = qualityCap();
  const withinCap = renditions.filter((rendition) => {
    const side = shortSide(rendition);
    return side > 0 && side <= cap;
  });

  // 已按码率降序，取封顶范围内最高的一档
  if (withinCap.length) return withinCap[0].url;
  // 所有档位都高于封顶（例如只有大档）：退回最低档
  return renditions[renditions.length - 1].url;
}
