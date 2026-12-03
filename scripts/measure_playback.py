"""弱网下量化 Feed 首帧（TTFF）与卡顿。

依赖系统 Python 3.9+ 的 playwright：
  python3 -m pip install playwright && python3 -m playwright install chromium

用法（仓库根目录）：
  python3 scripts/measure_playback.py --url http://localhost:5173 --runs 5

结果写入 test-results/[YYYY-MM-DD]-p0-playback/。
"""

import argparse
import json
import statistics
import time
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[1]

READ_RECORD_JS = """
(idx) => {
  const video = document.querySelector(`.slide-wrap[data-index="${idx}"] video`);
  if (!video) return null;
  const id = video.dataset.videoId;
  const record = window.__feedPlayback?.videos?.[id];
  return { id, record: record ?? null };
}
"""

SCROLL_JS = """
(idx) => {
  const feed = document.querySelector('.feed');
  if (!feed) return false;
  feed.scrollTo({ top: window.innerHeight * idx, behavior: 'smooth' });
  return true;
}
"""


def wait_for_ttff(page, index: int, timeout_s: float):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        data = page.evaluate(READ_RECORD_JS, index)
        if data and data.get("record") and data["record"].get("ttffMs") is not None:
            return data
        page.wait_for_timeout(200)
    return page.evaluate(READ_RECORD_JS, index)


def summarize(snapshots):
    rows = []
    for snap in snapshots:
        record = (snap.get("metrics") or {}).get("record") or {}
        rows.append(
            {
                "run": snap["run"],
                "video_id": (snap.get("metrics") or {}).get("id"),
                "ttff_ms": record.get("ttffMs"),
                "load_ms": record.get("loadMs"),
                "stalls": record.get("stalls", 0),
                "stall_ms": record.get("stallMs", 0),
            }
        )
    ttffs = [row["ttff_ms"] for row in rows if row["ttff_ms"] is not None]
    return {
        "runs": rows,
        "ttff_avg_ms": round(sum(ttffs) / len(ttffs)) if ttffs else None,
        "ttff_median_ms": round(statistics.median(ttffs)) if ttffs else None,
        "ttff_max_ms": max(ttffs) if ttffs else None,
        "stall_total": sum(row["stalls"] for row in rows),
        "stall_total_ms": sum(row["stall_ms"] for row in rows),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="弱网播放流畅度测量")
    parser.add_argument("--url", default="http://localhost:5173")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--down-kbps", type=int, default=1536, help="0 表示不限速")
    parser.add_argument("--up-kbps", type=int, default=768)
    parser.add_argument("--latency-ms", type=int, default=150)
    parser.add_argument("--timeout", type=float, default=20.0, help="单条等待播放秒数")
    parser.add_argument("--step-wait-ms", type=int, default=2000)
    parser.add_argument("--out-dir", default=None)
    parser.add_argument("--headed", action="store_true")
    parser.add_argument(
        "--browser-channel",
        default="chrome",
        help="默认用本机 Chrome；传空字符串则用 Playwright 内置 Chromium",
    )
    args = parser.parse_args()

    stamp = datetime.now()
    out_dir = Path(
        args.out_dir or REPO_ROOT / "test-results" / f"{stamp:%Y-%m-%d}-p0-playback"
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    run_name = f"playback-{stamp:%H%M%S}"
    screenshots = out_dir / run_name
    screenshots.mkdir(exist_ok=True)

    snapshots = []
    started = time.monotonic()
    with sync_playwright() as p:
        launch_kwargs = {"headless": not args.headed}
        if args.browser_channel:
            launch_kwargs["channel"] = args.browser_channel
        browser = p.chromium.launch(**launch_kwargs)
        context = browser.new_context(viewport={"width": 420, "height": 900})
        page = context.new_page()

        if args.down_kbps > 0:
            session = context.new_cdp_session(page)
            session.send("Network.enable")
            session.send(
                "Network.emulateNetworkConditions",
                {
                    "offline": False,
                    "latency": args.latency_ms,
                    "downloadThroughput": args.down_kbps * 1024 // 8,
                    "uploadThroughput": args.up_kbps * 1024 // 8,
                },
            )

        page.goto(args.url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector(".slide-video", timeout=30000)
        # 首条视频需要主动播放，等待容器完成 IntersectionObserver 回调
        page.wait_for_timeout(500)

        for index in range(args.runs):
            if index > 0:
                page.evaluate(SCROLL_JS, index)
                page.wait_for_timeout(args.step_wait_ms)

            result = wait_for_ttff(page, index, args.timeout)
            snapshot = {
                "run": index + 1,
                "elapsed_ms": round((time.monotonic() - started) * 1000),
                "metrics": result,
            }
            snapshots.append(snapshot)
            page.screenshot(path=str(screenshots / f"run-{index + 1}.png"))

            if result is None:
                print(f"run {index + 1}: 超时未拿到该条视频的 TTFF")
            else:
                record = (result.get("record") or {})
                print(
                    f"run {index + 1}: TTFF={record.get('ttffMs')}ms "
                    f"load={record.get('loadMs')}ms "
                    f"stalls={record.get('stalls', 0)} "
                    f"stall={record.get('stallMs', 0)}ms"
                )

        browser.close()

    summary = summarize(snapshots)
    report = {
        "url": args.url,
        "network": {
            "down_kbps": args.down_kbps,
            "up_kbps": args.up_kbps,
            "latency_ms": args.latency_ms,
        },
        "summary": summary,
        "snapshots": snapshots,
        "screenshots": str(screenshots),
    }
    json_path = out_dir / f"{run_name}.json"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2))

    lines = [
        f"URL: {args.url}",
        f"限速: {args.down_kbps} kbps 下行 / {args.latency_ms} ms RTT",
        f"TTFF 平均: {summary['ttff_avg_ms']} ms，中位数: {summary['ttff_median_ms']} ms，"
        f"最大: {summary['ttff_max_ms']} ms",
        f"卡顿: {summary['stall_total']} 次，共 {summary['stall_total_ms']} ms",
    ]
    lines += [
        f"  run {row['run']}: TTFF={row['ttff_ms']}ms load={row['load_ms']}ms "
        f"stalls={row['stalls']} stall={row['stall_ms']}ms"
        for row in summary["runs"]
    ]
    summary_path = out_dir / f"{run_name}.txt"
    summary_path.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\n报告: {json_path}")


if __name__ == "__main__":
    main()
