"""HTTP Range 头解析。

只支持单段 Range（浏览器播放 `<video>` 的常规行为）：
    bytes=0-1023     前 1 KB
    bytes=4000-      从 4000 到文件末尾
    bytes=-500       最后 500 字节
多段 Range 返回不可满足，交给调用方回 416。
"""


class RangeNotSatisfiable(Exception):
    """Range 非法或越界。"""


def parse_range_header(header: str, size: int) -> tuple[int, int]:
    """返回闭区间 (start, end)，单位为字节。"""
    if size <= 0:
        raise RangeNotSatisfiable
    if not header.startswith("bytes="):
        raise RangeNotSatisfiable

    spec = header[len("bytes=") :].strip()
    if "," in spec:  # 多段暂不支持
        raise RangeNotSatisfiable

    start_text, sep, end_text = spec.partition("-")
    if sep == "":
        raise RangeNotSatisfiable

    if start_text == "":
        # 后缀区间：bytes=-500
        try:
            suffix = int(end_text)
        except ValueError as exc:
            raise RangeNotSatisfiable from exc
        if suffix <= 0:
            raise RangeNotSatisfiable
        return max(0, size - suffix), size - 1

    try:
        start = int(start_text)
        end = int(end_text) if end_text else size - 1
    except ValueError as exc:
        raise RangeNotSatisfiable from exc

    if start < 0 or start >= size or end < start:
        raise RangeNotSatisfiable

    return start, min(end, size - 1)
