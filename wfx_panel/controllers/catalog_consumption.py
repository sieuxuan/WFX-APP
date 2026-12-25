"""Upload Consumption: một file, nhiều Style Apparel.

Controller giữ phần không cần Chrome (đọc danh sách Style, tra tên trong Thư
viện Article, chụp lại file cần upload) và tiến độ của lượt đang chạy. Tiến độ
nằm ở đây chứ không chỉ trong kết quả automation, để một lượt đăng nhập lại
giữa chừng không chạy lại Style đã xong.
"""

from __future__ import annotations

import shutil
import uuid
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from wfx_panel.controllers.catalog import CatalogController

from wfx_panel import constants
from wfx_panel.stores import article_library
from wfx_panel.workbooks.consumption import (
    MAX_LIST_ROWS,
    ConsumptionListError,
    ConsumptionListRow,
    read_consumption_list,
)

CATEGORY = "Apparel"
ALLOWED_SUFFIXES = frozenset({".xlsx", ".xls", ".xlsm"})
MAX_FILE_BYTES = 100 * 1024 * 1024
MAX_COMMENT_LENGTH = 200
MIN_NAME_LENGTH = 4
# WFX nối các trường của lượt Save bằng hai ký tự này.
RESERVED_CHARACTERS = ("|", "~")
SNAPSHOT_DIR = "consumption-upload-cache"


def _failure(code: str, message: str, **data: Any) -> dict:
    return {"ok": False, "code": code, "message": message, **data}


def _clean_codes(codes: Iterable[object] | None) -> list[str]:
    unique: dict[str, str] = {}
    for raw in codes if isinstance(codes, (list, tuple)) else ():
        code = " ".join(str(raw or "").split())
        if code:
            unique.setdefault(code.casefold(), code)
    return list(unique.values())


class ConsumptionUploadController:
    def __init__(self, catalog: CatalogController) -> None:
        self._panel = catalog._panel

    # -- danh sách Style ---------------------------------------------------
    def scan_season(self, season: str) -> dict:
        value = " ".join(str(season or "").split())
        if len(value) < 2:
            return _failure("CONSUMPTION_SEASON_REQUIRED", "Hãy nhập Mùa, ví dụ SS28 SMS.")
        panel = self._panel

        def action() -> dict:
            return panel._login.list_catalog_styles_by_season(
                constants.CATEGORIES[CATEGORY], value, panel._log
            )

        return panel._run("scan_consumption_season", action, {"season": value})

    def import_styles(self, file_path: str) -> dict:
        """Đọc form Excel và tra tên trong máy; không chạm Chrome."""
        source = Path(str(file_path or "")).expanduser()
        try:
            rows = read_consumption_list(source)
        except ConsumptionListError as error:
            detail = f" {error.errors[0]}" if error.errors else ""
            return _failure(
                error.code, f"{error.message}{detail}", errors=list(error.errors)
            )
        styles, errors = self._resolve_rows(rows)
        if not styles:
            return _failure(
                "CONSUMPTION_LIST_INVALID",
                f"Không nhận được Style nào từ file. {errors[0]}",
                errors=errors,
            )
        skipped = f" {len(errors)} dòng chưa nhận được, xem bên dưới." if errors else ""
        return {
            "ok": True,
            "code": "CONSUMPTION_STYLES_READY",
            "message": f"Đã nhận {len(styles)} Style từ {source.name}.{skipped}",
            "styles": styles,
            "errors": errors,
            "file_name": source.name,
        }

    def _resolve_rows(
        self, rows: list[ConsumptionListRow]
    ) -> tuple[list[dict], list[str]]:
        document = article_library.load_cached(self._panel._base_dir)
        index = (
            article_library.suggestion_index(document, CATEGORY, "article_name")
            if document
            else []
        )
        names = {entry[2].casefold(): entry[3] for entry in index}
        styles: dict[str, dict] = {}
        errors: list[str] = []
        for row in rows:
            code = row.code
            if not code:
                matches = _codes_for_name(index, row.name)
                if len(matches) != 1:
                    errors.append(
                        f"Dòng {row.source_row}: "
                        + _name_problem(row.name, matches, bool(index))
                    )
                    continue
                code = matches[0]
            styles.setdefault(
                code.casefold(),
                {
                    "code": code,
                    "name": names.get(code.casefold()) or row.name,
                    "season": "",
                },
            )
        return list(styles.values()), errors

    # -- upload ------------------------------------------------------------
    def start(
        self, file_path: str, comment: str, codes: Iterable[object] | None
    ) -> dict:
        source = Path(str(file_path or "")).expanduser()
        note = " ".join(str(comment or "").split())
        targets = _clean_codes(codes)
        problem = _file_problem(source)
        if problem:
            return _failure("CONSUMPTION_FILE_INVALID", problem)
        if len(note) > MAX_COMMENT_LENGTH or any(c in note for c in RESERVED_CHARACTERS):
            return _failure(
                "CONSUMPTION_COMMENT_INVALID",
                f"Comment tối đa {MAX_COMMENT_LENGTH} ký tự và không chứa | hoặc ~.",
            )
        if not targets:
            return _failure("CONSUMPTION_STYLE_REQUIRED", "Hãy chọn ít nhất một Style.")
        if len(targets) > MAX_LIST_ROWS:
            return _failure(
                "CONSUMPTION_STYLE_REQUIRED",
                f"Mỗi lượt tối đa {MAX_LIST_ROWS} Style; đang chọn {len(targets)}.",
            )
        panel = self._panel
        method = "start_consumption_upload"
        # Mọi Style phải nhận cùng một nội dung, kể cả khi người dùng sửa hoặc
        # lưu đè file gốc giữa lượt.
        folder = Path(panel._base_dir) / SNAPSHOT_DIR / uuid.uuid4().hex
        done: dict[str, dict] = {}

        def remember(row: dict) -> None:
            done[row["code"].casefold()] = row

        def action() -> dict:
            snapshot = folder / source.name
            if not snapshot.is_file():
                try:
                    folder.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, snapshot)
                except OSError:
                    return _failure(
                        "CONSUMPTION_FILE_INVALID",
                        "Không đọc được file. Hãy đóng file trong Excel rồi thử lại.",
                    )
            remaining = [code for code in targets if code.casefold() not in done]
            result = panel._login.upload_consumption_file(
                constants.CATEGORIES[CATEGORY],
                snapshot,
                remaining,
                note,
                panel._log,
                progress=panel._progress_for(method),
                on_row=remember,
            )
            return {**result, "rows": [
                {key: row[key] for key in ("code", "status", "message")}
                for row in done.values()
            ]}

        try:
            return panel._run(method, action, {"row_count": len(targets)})
        finally:
            shutil.rmtree(folder, ignore_errors=True)


def _file_problem(source: Path) -> str:
    if not source.is_file():
        return "Không tìm thấy file cần upload. Hãy chọn lại file."
    if source.suffix.casefold() not in ALLOWED_SUFFIXES:
        return "Chỉ upload được file Excel (.xlsx, .xls, .xlsm)."
    if any(character in source.name for character in RESERVED_CHARACTERS):
        return "Tên file không được chứa ký tự ~. Hãy đổi tên file rồi chọn lại."
    size = source.stat().st_size
    if size == 0:
        return "File đang trống. Hãy chọn lại file."
    if size > MAX_FILE_BYTES:
        return "File vượt quá 100 MB, WFX không nhận."
    return ""


def _codes_for_name(index: Iterable[tuple], name: str) -> list[str]:
    """Code khớp đúng tên; không có thì Code có tên chứa chuỗi đã nhập."""
    needle = name.casefold()
    exact: dict[str, str] = {}
    partial: dict[str, str] = {}
    for key, _name, code, *_rest in index:
        if not code:
            continue
        if key == needle:
            exact.setdefault(code.casefold(), code)
        elif len(needle) >= MIN_NAME_LENGTH and needle in key:
            partial.setdefault(code.casefold(), code)
    return list((exact or partial).values())


def _name_problem(name: str, matches: list[str], has_library: bool) -> str:
    if not has_library:
        return "chưa có Thư viện Article để tra tên, hãy điền Style Code."
    if not matches:
        return f"không tìm thấy Style tên “{name}”."
    shown = ", ".join(matches[:3]) + ("…" if len(matches) > 3 else "")
    return f"tên “{name}” khớp {len(matches)} Style ({shown}), hãy điền Style Code."
