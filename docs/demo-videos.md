# 演示视频素材

## 1. 已下载素材

位置：`data/samples/`（`data/` 已被 git 忽略，仅本机使用）

| 文件 | 时长 | 分辨率 | 大小 | SHA-256 | 来源 / 许可 |
|---|---|---|---|---|---|
| `bbb-720p-10s.mp4` | 10.0s | 1280×720 | 946 KB | `18b99ec2…f75` | Big Buck Bunny，Blender Foundation CC-BY 3.0；编码来自 test-videos.co.uk |
| `jellyfish-720p-10s.mp4` | 10.0s | 1280×720 | 1.0 MB | `24573056…057` | test-videos.co.uk 测试素材，仅本地演示 |
| `mdn-flower.mp4` | 5.0s | 960×540 | 1.1 MB | `0cd83d94…451` | MDN Web Docs，CC0 |
| `mdn-friday.mp4` | 6.2s | 640×480 | 503 KB | `339504ac…e90` | MDN Web Docs，CC0 |
| `sintel-720p-10s.mp4` | 10.0s | 1280×720 | 1.0 MB | `113fabea…8e7` | Sintel，Blender Foundation CC-BY 3.0；编码来自 test-videos.co.uk |

完整 SHA-256：

```text
18b99ec25f32f6bd2223aa54e4b5632533328bf5cc81c283eba7604c42649f75  bbb-720p-10s.mp4
245730569c806849a3c2b942cbe31056efc76f32fd8bee79780986e19c9a6057  jellyfish-720p-10s.mp4
0cd83d944a6ca7822b4a8306cecc60a36e859b041f6702c6a1ad9ead78924451  mdn-flower.mp4
339504acdef44f4e50c760e657cf76a8df60f25c91a239682abda56ac1886e90  mdn-friday.mp4
113fabea3dee98ab1d4093d0d1daf098531298f3fb92cff3b5d12fd425a048e7  sintel-720p-10s.mp4
```

重新下载：

```bash
mkdir -p data/samples && cd data/samples

curl -fL -o mdn-flower.mp4 \
  "https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4"
curl -fL -o mdn-friday.mp4 \
  "https://interactive-examples.mdn.mozilla.net/media/cc0-videos/friday.mp4"
curl -fL -o bbb-720p-10s.mp4 \
  "https://test-videos.co.uk/vids/bigbuckbunny/mp4/h264/720/Big_Buck_Bunny_720_10s_1MB.mp4"
curl -fL -o jellyfish-720p-10s.mp4 \
  "https://test-videos.co.uk/vids/jellyfish/mp4/h264/720/Jellyfish_720_10s_1MB.mp4"
curl -fL -o sintel-720p-10s.mp4 \
  "https://test-videos.co.uk/vids/sintel/mp4/h264/720/Sintel_720_10s_1MB.mp4"
```

## 2. 生成竖屏演示素材（FFmpeg 安装后）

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
  python src/backend/scripts/seed_demo_videos.py
```

脚本会：

- 读取 `data/samples/` 下的 5 条视频；
- 计算文件 SHA-256，跳过已存在的记录（幂等）；
- 复制到 `data/originals/{video_id}/original.mp4` 与 `data/transcoded/{video_id}/{quality}.mp4`；
- 写入 `videos` 与 `video_renditions`，状态直接为 `ready`。

注意：**这不是真实转码**，只是把源文件复制成成品，用于 UI / Range 联调。上传同一条素材时，因为 `file_hash` 已存在，会命中秒传；想完整演示上传 → 转码，请使用第 2 节生成的竖屏素材或删掉种子记录。

## 4. 演示建议

1. 先跑种子脚本，打开前端 Feed，验证滑动、自动播放、预加载统计。
2. 浏览器 Network 面板确认 `206 Partial Content` 与 `Content-Range`。
3. FFmpeg 就绪后，上传 `data/samples/vertical-*.mp4` 走完整上传 → 转码链路。
4. 再用同一文件上传一次，演示秒传。
