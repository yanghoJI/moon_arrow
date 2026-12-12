import json
import re
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Optional

DEFAULT_SPREADSHEET_URL = (
    "https://docs.google.com/spreadsheets/d/"
    "1A6Y1lS0ol4r4r1wro0c9dC4Xi-MkpYrhZ38QRVpvEoM"
    "/edit?usp=sharing"
)
CONFIG_PATH = Path("sheet_config.json")
SPREADSHEET_ID_PATTERN = re.compile(r"/spreadsheets/d/([a-zA-Z0-9_-]+)")


def parse_spreadsheet_id(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("구글 시트 주소를 입력하세요.")

    match = SPREADSHEET_ID_PATTERN.search(value)
    if match:
        return match.group(1)

    if re.fullmatch(r"[a-zA-Z0-9_-]{20,}", value):
        return value

    raise ValueError("구글 시트 공유 주소 형식이 올바르지 않습니다.")


def _load_config() -> dict:
    if not CONFIG_PATH.exists():
        return {}
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def spreadsheet_url(spreadsheet_id: str) -> str:
    return f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit?usp=sharing"


def get_spreadsheet_id() -> str:
    return _configured_id(_load_config())


def _configured_id(config: dict) -> str:
    saved_id = config.get("spreadsheet_id", "")
    if saved_id:
        return saved_id
    return parse_spreadsheet_id(DEFAULT_SPREADSHEET_URL)


def sheet_history() -> list:
    config = _load_config()
    current_id = _configured_id(config)
    history = config.get("history", [])
    if not any(entry["spreadsheet_id"] == current_id for entry in history):
        history = [{"spreadsheet_id": current_id, "title": "", "last_used": ""}, *history]
    return [
        {**entry, "url": spreadsheet_url(entry["spreadsheet_id"]),
         "active": entry["spreadsheet_id"] == current_id}
        for entry in history
    ]


def get_csv_url(sheet_name: str, spreadsheet_id: Optional[str] = None) -> str:
    spreadsheet_id = spreadsheet_id or get_spreadsheet_id()
    return (
        f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}"
        f"/gviz/tq?tqx=out:csv&sheet={sheet_name}"
    )


def save_spreadsheet_id(spreadsheet_id: str, title: str, previous_title: str = "") -> None:
    history = sheet_history()
    existing_title = next(
        (entry["title"] for entry in history if entry["spreadsheet_id"] == spreadsheet_id), ""
    )
    updated_entry = {
        "spreadsheet_id": spreadsheet_id,
        "title": title or existing_title,
        "last_used": datetime.now().astimezone().isoformat(sep=" ", timespec="minutes"),
    }
    entries = []
    for entry in history:
        if entry["spreadsheet_id"] == spreadsheet_id:
            entries.append(updated_entry)
        else:
            entries.append({
                "spreadsheet_id": entry["spreadsheet_id"],
                "title": entry["title"] or (previous_title if entry["active"] else ""),
                "last_used": entry["last_used"],
            })
    if not any(entry["spreadsheet_id"] == spreadsheet_id for entry in history):
        entries.append(updated_entry)
    config = {
        "spreadsheet_id": spreadsheet_id,
        "spreadsheet_url": spreadsheet_url(spreadsheet_id),
        "history": entries,
    }
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=CONFIG_PATH.parent, delete=False) as file:
        temporary_path = Path(file.name)
        try:
            json.dump(config, file, ensure_ascii=False, indent=2)
            file.close()
            temporary_path.replace(CONFIG_PATH)
        finally:
            temporary_path.unlink(missing_ok=True)
