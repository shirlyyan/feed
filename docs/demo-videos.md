# 演示视频素材

## 1. 已下载素材

位置：`data/samples/`（`data/` 已被 git 忽略，仅本机使用）

| 文件 | 时长 | 分辨率 | 大小 | 音轨 | 来源 / 许可 |
|---|---|---|---|---|---|
| `w3c-bunny-trailer.mp4` | 33.0s | 853×480 | 11 MB | AAC 5.1 | Big Buck Bunny，Blender Foundation CC-BY 3.0；W3C HTML5 示例 |
| `w3c-sintel-trailer.mp4` | 52.2s | 854×480 | 4.2 MB | AAC 2ch | Sintel，Blender Foundation CC-BY 3.0；W3C HTML5 示例 |
| `w3c-movie_300.mp4` | 300.0s | 320×240 | 2.6 MB | AAC 1ch | W3C HTML5 示例素材，仅本地演示；再分发前请确认许可 |
| `mdn-flower.mp4` | 5.0s | 960×540 | 1.1 MB | AAC 2ch | MDN Web Docs，CC0 |
| `mdn-friday.mp4` | 6.2s | 640×480 | 503 KB | AAC 2ch | MDN Web Docs，CC0 |
| `filesamples-ocean-960x400.mp4` | 46.6s | 960×400 | 17 MB | AAC 2ch | filesamples.com 示例素材，仅本地演示 |

> 之前使用的 test-videos.co.uk 720p 样片只有 H.264 视频轨、没有音轨，已移除。
> 当前 6 条素材均已通过 `afinfo` 确认包含 AAC 音轨。

完整 SHA-256：

```text
b2ded9ae5a20fa36ca8cec49ef923bffb5e1a51d9e8c1f8336273d2fa9d35ff0  w3c-bunny-trailer.mp4
b670602fa00934ca27c4351bb0efe7ea7a07fae57284e44226025eeed7c51254  w3c-sintel-trailer.mp4
80c548058688a577ce9ca501cf9807311b95cc526cc82d292ec7e138e42257de  w3c-movie_300.mp4
0cd83d944a6ca7822b4a8306cecc60a36e859b041f6702c6a1ad9ead78924451  mdn-flower.mp4
339504acdef44f4e50c760e657cf76a8df60f25c91a239682abda56ac1886e90  mdn-friday.mp4
be278117d82975288e69652a42db9ef32c8aa8f48be251ebd2043731ea2da568  filesamples-ocean-960x400.mp4
```

检查音轨：

```bash
for f in data/samples/*.mp4; do
  echo "=== $f"
  afinfo "$f" | head -6
done
```

重新下载：

```bash
mkdir -p data/samples && cd data/samples

curl -fL -o w3c-bunny-trailer.mp4 \
  "https://media.w3.org/2010/05/bunny/trailer.mp4"
curl -fL -o w3c-sintel-trailer.mp4 \
  "https://media.w3.org/2010/05/sintel/trailer.mp4"
curl -fL -o w3c-movie_300.mp4 \
  "https://media.w3.org/2010/05/video/movie_300.mp4"
curl -fL -o mdn-flower.mp4 \
  "https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4"
curl -fL -o mdn-friday.mp4 \
  "https://interactive-examples.mdn.mozilla.net/media/cc0-videos/friday.mp4"
curl -fL -o filesamples-ocean-960x400.mp4 \
  "https://filesamples.com/samples/video/mp4/sample_960x400_ocean_with_audio.mp4"
```

## 2. 生成竖屏演示素材（FFmpeg 安装后）

合成的竖屏素材自带正弦音轨，适合演示 9:16 滑动播放。

```bash
mkdir -p data/samples

# 1080x1920，8 秒
ffmpeg -y -f lavfi -i "testsrc2=size=1080x1920:rate=30:duration=8" \
  -f lavfi -i "sine=frequency=440:duration=8" \
  -vf "hue=h=0" -c:v libx264 -preset veryfast -pix_fmt yuv420p \
  -c:a aac -b:a 96k -shortest -movflags +faststart \
  data/samples/vertical-a-1080x1920.mp4

# 1080x1920，6 秒，换色相
ffmpeg -y -f lavfi -i "testsrc2=size=1080x1920:rate=30:duration=6" \
  -f lavfi -i "sine=frequency=660:duration=6" \
  -vf "hue=h=120" -c:v libx264 -preset veryfast -pix_fmt yuv420p \
  -c:a aac -b:a 96k -shortest -movflags +faststart \
  data/samples/vertical-b-1080x1920.mp4

# 720x1280，10 秒
ffmpeg -y -f lavfi -i "testsrc2=size=720x1280:rate=30:duration=10" \
  -f lavfi -i "sine=frequency=880:duration=10" \
  -vf "hue=h=240" -c:v libx264 -preset veryfast -pix_fmt yuv420p \
  -c:a aac -b:a 96k -shortest -movflags +faststart \
  data/samples/vertical-c-720x1280.mp4

# 横屏对照
ffmpeg -y -f lavfi -i "testsrc2=size=1280x720:rate=30:duration=8" \
  -f lavfi -i "sine=frequency=520:duration=8" \
  -vf "hue=h=60" -c:v libx264 -preset veryfast -pix_fmt yuv420p \
  -c:a aac -b:a 96k -shortest -movflags +faststart \
  data/samples/landscape-1280x720.mp4
```

## 3. 无需 FFmpeg 快速填充 Feed

用途：FFmpeg 尚未安装时，也能演示 Feed 滑动、HTTP Range 与预加载。

```bash
PYTHONPATH=src/backend uv run --project src/backend \
  python src/backend/scripts/seed_demo_videos.py --reset
```

脚本会：

- 先删除历史种子视频（含旧的无声音素材）及其存储文件；
- 读取 `data/samples/` 下的 6 条带音频视频；
- 计算文件 SHA-256，跳过已存在的记录（幂等）；
- 复制到 `data/originals/{video_id}/original.mp4` 与 `data/transcoded/{video_id}/{quality}.mp4`；
- 写入 `videos` 与 `video_renditions`，状态直接为 `ready`。

注意：**这不是真实转码**，只是把源文件复制成成品，用于 UI / Range 联调。上传同一条素材时，因为 `file_hash` 已存在，会命中秒传；想完整演示上传 → 转码，请使用第 2 节生成的竖屏素材或先清掉种子记录。

## 4. 演示建议

1. 先跑种子脚本，打开前端 Feed，验证滑动、自动播放、声音、预加载统计。
2. 浏览器 Network 面板确认 `206 Partial Content` 与 `Content-Range`。
3. 默认静音自动播放；点击画面或右上角按钮开启声音，开关是全局的，切到下一条视频仍保持。
4. FFmpeg 就绪后，上传 `data/samples/vertical-*.mp4` 走完整上传 → 转码链路。
5. 再用同一文件上传一次，演示秒传。
