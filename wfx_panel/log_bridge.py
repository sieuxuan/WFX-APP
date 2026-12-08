from __future__ import annotations

import json
import re
import time

_TIMESTAMP_RE = re.compile(r"^\[\d{2}:\d{2}:\d{2}\]")
_URL_QUERY_RE = re.compile(
    r"(https?://[^\s?#]+)(\?[^\s#]*)?",
    re.IGNORECASE,
)
_SENSITIVE_ASSIGNMENT_RE = re.compile(
    r"""(?ix)
    \b(
        password|passwd|cookie|sessionid|loginid|userid|remoteip|
        access_token|token|authorization|auth|
        query|article_code|style_code|buyer_reference
    )\b
    \s*([:=])\s*
    (?:
        "(?:[^"\\]|\\.)*" |
        '(?:[^'\\]|\\.)*' |
        [^\s,;]+
    )
    """
)
_BUSINESS_DETAIL_RE = re.compile(
    r"""(?ix)
    (
        lọc\s+(?:gần\s+đúng|chính\s+xác) |
        kết\s+quả\s+grid |
        đã\s+nhập\s+query |
        (?:đang|đã)\s+mở\s+style |
        một\s+kết\s+quả,\s+đang\s+mở |
        đang\s+mở\s+buyer\s+đầu\s+tiên
    )
    \s*[:=]?\s*.*
    """
)


def sanitize_log_text(value: object) -> str:
    """Che credential, URL query và dữ liệu nghiệp vụ trước mọi nơi hiển thị/lưu."""
    text = str(value)
    text = _URL_QUERY_RE.sub(
        lambda match: (
            f"{match.group(1)}?[REDACTED]"
            if match.group(2)
            else match.group(1)
        ),
        text,
    )
    text = _SENSITIVE_ASSIGNMENT_RE.sub(
        lambda match: f"{match.group(1)}{match.group(2)}[REDACTED]",
        text,
    )
    text = _BUSINESS_DETAIL_RE.sub(
        lambda match: f"{match.group(1)}: [REDACTED]",
        text,
    )
    return text


def js_string(value: str) -> str:
    """JSON-encode a string so it can be embedded directly in evaluate_js."""
    return json.dumps(str(value), ensure_ascii=False)


def format_log_line(message: str) -> str:
    text = sanitize_log_text(message)
    if _TIMESTAMP_RE.match(text):
        return text
    return f"[{time.strftime('%H:%M:%S')}] {text}"


def strip_log_timestamp(line: str) -> str:
    """Bỏ tiền tố ``[HH:MM:SS]`` (file log tự ghi ngày giờ đầy đủ)."""
    return _TIMESTAMP_RE.sub("", str(line), count=1).lstrip()


def format_run_log_line(message: str, started: float | None) -> str:
    """Dòng log của một Run ID: ``[HH:MM:SS.mmm] +1.25s nội dung``.

    Mili giây và thời gian tính từ đầu lượt cho thấy flow dồn thời gian vào
    bước nào — giờ:phút:giây trơn không phân biệt được hai dòng cùng giây.
    """
    text = _TIMESTAMP_RE.sub("", sanitize_log_text(message), count=1).lstrip()
    now = time.time()
    stamp = time.strftime("%H:%M:%S", time.localtime(now))
    stamp += f".{int((now % 1) * 1000):03d}"
    if started is None:
        return f"[{stamp}] {text}"
    elapsed = max(0.0, time.monotonic() - started)
    return f"[{stamp}] +{elapsed:.2f}s {text}"
