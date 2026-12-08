"""Log kỹ thuật bền trên đĩa: ``DATA_DIR/logs/wfx-panel.log``.

Log trong UI chỉ sống trong bộ nhớ (300 dòng) nên tắt app, WebView2 tự mở
lại hay app chạy cả ngày ở khay hệ thống là mất đúng đoạn cần đọc khi debug.
File này giữ mọi dòng đã qua ``sanitize_log_text`` kèm ngày giờ tới mili giây,
xoay vòng ở 2 MB và giữ 3 bản cũ (tổng tối đa ~8 MB).

Ghi log là phụ trợ: mọi lỗi I/O đều bị nuốt, không bao giờ làm hỏng flow.
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path

LOG_DIR_NAME = "logs"
LOG_NAME = "wfx-panel.log"
MAX_BYTES = 2 * 1024 * 1024
BACKUP_COUNT = 3

_LOCK = threading.Lock()
_HEADER_WRITTEN: set[Path] = set()


def log_dir(base_dir: Path) -> Path:
    return Path(base_dir) / LOG_DIR_NAME


def log_path(base_dir: Path) -> Path:
    return log_dir(base_dir) / LOG_NAME


def _timestamp() -> str:
    now = time.time()
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)) + (
        f".{int((now % 1) * 1000):03d}"
    )


def _rotate(path: Path) -> None:
    for index in range(BACKUP_COUNT - 1, 0, -1):
        older = path.with_name(f"{path.name}.{index}")
        if older.exists():
            os.replace(older, path.with_name(f"{path.name}.{index + 1}"))
    os.replace(path, path.with_name(f"{path.name}.1"))


def _header(app_version: str) -> str:
    return (
        f"{_timestamp()} ===== WFX Smart {app_version or '?'} · "
        f"pid {os.getpid()} bắt đầu ghi log ====="
    )


def append(base_dir: Path | None, line: str, *, app_version: str = "") -> None:
    """Thêm một dòng (đã sanitize) vào file log; nuốt mọi lỗi I/O."""
    if base_dir is None:
        return
    text = str(line).replace("\r", " ")
    if not text.strip():
        return
    path = log_path(base_dir)
    try:
        with _LOCK:
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                if path.stat().st_size >= MAX_BYTES:
                    _rotate(path)
            except FileNotFoundError:
                pass
            entries = []
            if path not in _HEADER_WRITTEN:
                _HEADER_WRITTEN.add(path)
                entries.append(_header(app_version))
            stamp = _timestamp()
            # Dòng nhiều dòng (stack, Playwright call log) thụt lề để mỗi bản
            # ghi vẫn bắt đầu bằng ngày giờ và grep/đọc theo dòng không lẫn.
            first, *rest = text.split("\n")
            entries.append(f"{stamp} {first}")
            entries.extend(f"{' ' * len(stamp)}   {part}" for part in rest if part.strip())
            with path.open("a", encoding="utf-8") as handle:
                handle.write("\n".join(entries) + "\n")
    except OSError:
        return
