import csv
import io
import math
import time
from html.parser import HTMLParser
from typing import Optional, TypedDict

import httpx

from services import settings

RANK_REQUIRED_HEADERS = (
    "작대",
    "이름",
    "그룹",
    "덤",
    "합시",
    "총합",
    "1순 합",
    "2순 합",
    "3순 합",
)
ROUND_SHOT_HEADERS = (
    ("1-1", "1-2", "1-3", "1-4", "1-5"),
    ("2-1", "2-2", "2-3", "2-4", "2-5"),
    ("3-1", "3-2", "3-3", "3-4", "3-5"),
)
NOTICE_HEADERS = ("공지시간", "내용", "공개 여부")
SIT_OUT_GROUPS = {"-", "자불"}

class RankItem(TypedDict):
    name: str
    squad_num: str
    group: str
    dum: str
    hap_si: int
    total: int
    first_round_sum: int
    second_round_sum: int
    third_round_sum: int
    first_round_shots: list
    second_round_shots: list
    third_round_shots: list
    first_round_display: str
    second_round_display: str
    third_round_display: str
    is_sit_out: bool


class NoticeItem(TypedDict):
    time: str
    body: str


class SquadMember(TypedDict):
    name: str
    group: str
    is_sit_out: bool


class SquadItem(TypedDict):
    squad_num: str
    members: list[SquadMember]


def _safe_int(value: str) -> int:
    try:
        return int(value.strip())
    except (ValueError, AttributeError):
        return 0


def _find_header_index(rows: list, required_headers: tuple[str, ...]) -> int:
    required = set(required_headers)
    for index, row in enumerate(rows):
        headers = {value.strip() for value in row if value.strip()}
        if required.issubset(headers):
            return index
    missing = ", ".join(required_headers)
    raise ValueError(f"필수 헤더 행을 찾을 수 없습니다: {missing}")


def _validate_headers(headers: list, required_headers: tuple[str, ...]) -> None:
    header_set = {header.strip() for header in headers if header.strip()}
    missing = [header for header in required_headers if header not in header_set]
    for round_headers in ROUND_SHOT_HEADERS:
        missing.extend(header for header in round_headers if header not in header_set)
    if missing:
        raise ValueError(f"필수 헤더가 없습니다: {', '.join(missing)}")


def _row_to_dict(headers: list, cols: list) -> dict:
    row = {}
    for index, header in enumerate(headers):
        header = header.strip()
        if not header:
            continue
        row[header] = cols[index].strip() if index < len(cols) else ""
    return row


def _round_values(row: dict, headers: tuple[str, ...]) -> tuple[list[int], str]:
    values = [row.get(header, "").strip() for header in headers]

    if all(value == "" for value in values):
        return [0 for _ in headers], "-"

    shots = [_safe_int(value) for value in values]
    return shots, str(sum(shots))


def _rank_sort_key(item: dict, apply_gakgung_priority: bool = False) -> tuple:
    gakgung_priority = 0 if item["group"] == "각궁" else 1
    if not apply_gakgung_priority:
        gakgung_priority = 0
    return (
        -item["total"],
        gakgung_priority,
        -item["first_round_sum"],
        -item["second_round_sum"],
        -item["third_round_sum"],
    ) + tuple(-score for score in item["first_round_shots"])


async def _fetch_csv(url: str) -> list:
    async with httpx.AsyncClient(follow_redirects=True) as client:
        res = await client.get(f"{url}&t={int(time.time())}")
        res.raise_for_status()
        if res.text.strip().startswith("<"):
            raise ValueError("CSV 대신 HTML 응답이 왔습니다. (공유/권한 설정 확인 필요)")
        return list(csv.reader(io.StringIO(res.text)))


def _parse_rankings(rows: list) -> list:
    if not rows:
        return []

    header_index = _find_header_index(rows, RANK_REQUIRED_HEADERS)
    headers = rows[header_index]
    _validate_headers(headers, RANK_REQUIRED_HEADERS)

    items = []
    for cols in rows[header_index + 1:]:
        row = _row_to_dict(headers, cols)
        name = row.get("이름", "")
        if not name:
            continue
        first_round_shots, first_round_display = _round_values(row, ROUND_SHOT_HEADERS[0])
        second_round_shots, second_round_display = _round_values(row, ROUND_SHOT_HEADERS[1])
        third_round_shots, third_round_display = _round_values(row, ROUND_SHOT_HEADERS[2])
        items.append(RankItem(
            name=name,
            squad_num=row.get("작대", ""),
            group=row.get("그룹", ""),
            dum=row.get("덤", ""),
            hap_si=_safe_int(row.get("합시", "")),
            total=_safe_int(row.get("총합", "")),
            first_round_shots=first_round_shots,
            second_round_shots=second_round_shots,
            third_round_shots=third_round_shots,
            first_round_sum=_safe_int(row.get("1순 합", "")),
            second_round_sum=_safe_int(row.get("2순 합", "")),
            third_round_sum=_safe_int(row.get("3순 합", "")),
            first_round_display=first_round_display,
            second_round_display=second_round_display,
            third_round_display=third_round_display,
            is_sit_out=row.get("그룹", "") in SIT_OUT_GROUPS,
        ))

    return items


def available_groups(rankings: list) -> list:
    groups = {
        item["group"]
        for item in rankings
        if item.get("group") and not item.get("is_sit_out")
    }
    return sorted(groups)


def ranked_items(rankings: list, group: Optional[str] = None) -> list:
    items = [item for item in rankings if not item.get("is_sit_out")]
    if group:
        items = [item for item in items if item["group"] == group]
    return sorted(items, key=lambda item: _rank_sort_key(item, not group))


def eligible_team_players(rankings: list) -> list:
    return [player for player in rankings if not player.get("is_sit_out")]


def duplicate_participants(rankings: list) -> list:
    grouped = {}
    for item in rankings:
        name = item.get("name", "").strip()
        if not name:
            continue
        grouped.setdefault(name, []).append(item)
    duplicates = []
    for name, items in grouped.items():
        if len(items) > 1:
            duplicates.append({
                "name": name,
                "count": len(items),
                "groups": sorted({
                    "자불" if item.get("is_sit_out") else item.get("group") or "-"
                    for item in items
                }),
            })
    return sorted(duplicates, key=lambda item: item["name"])


def _parse_squads(rows: list) -> list:
    if not rows:
        return []

    header_index = _find_header_index(rows, ("작대", "이름"))
    headers = rows[header_index]

    squads: dict = {}
    for cols in rows[header_index + 1:]:
        row = _row_to_dict(headers, cols)
        squad_num = row.get("작대", "")
        name = row.get("이름", "")
        if squad_num and name:
            group = row.get("그룹", "")
            squads.setdefault(squad_num, []).append(SquadMember(
                name=name,
                group=group,
                is_sit_out=group in SIT_OUT_GROUPS,
            ))

    sorted_keys = sorted(squads, key=lambda k: int(k) if k.isdigit() else 0)
    return [SquadItem(squad_num=k, members=squads[k]) for k in sorted_keys]


async def fetch_rank_sheet(spreadsheet_id: Optional[str] = None) -> tuple:
    """rank 시트를 한 번만 fetch해서 rankings와 squads를 함께 반환."""
    rows = await _fetch_csv(settings.get_csv_url("rank", spreadsheet_id))
    return _parse_rankings(rows), _parse_squads(rows)


class _DocumentTitleParser(HTMLParser):
    title = ""

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            attrs = dict(attrs)
            if attrs.get("property") == "og:title":
                self.title = (attrs.get("content") or "").strip()


async def fetch_document_title(spreadsheet_id: str) -> str:
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=3) as client:
            response = await client.get(settings.spreadsheet_url(spreadsheet_id))
            response.raise_for_status()
    except httpx.HTTPError:
        return ""
    if response.url.host != "docs.google.com":
        return ""
    parser = _DocumentTitleParser()
    parser.feed(response.text)
    return parser.title


def team_score_diff(teams: list) -> int:
    if not teams:
        return 0
    totals = [team["hap_si_total"] for team in teams]
    return max(totals) - min(totals)


def _rebalance_by_swaps(teams: list) -> None:
    improved = True
    while improved:
        improved = False
        current_diff = team_score_diff(teams)
        best_swap = None
        best_diff = current_diff

        for left_index, left_team in enumerate(teams):
            for right_index in range(left_index + 1, len(teams)):
                right_team = teams[right_index]
                for left_member in left_team["members"]:
                    for right_member in right_team["members"]:
                        left_total = (
                            left_team["hap_si_total"]
                            - left_member["hap_si"]
                            + right_member["hap_si"]
                        )
                        right_total = (
                            right_team["hap_si_total"]
                            - right_member["hap_si"]
                            + left_member["hap_si"]
                        )
                        candidate_totals = [
                            team["hap_si_total"]
                            for team_index, team in enumerate(teams)
                            if team_index not in (left_index, right_index)
                        ] + [left_total, right_total]
                        candidate_diff = max(candidate_totals) - min(candidate_totals)
                        if candidate_diff < best_diff:
                            best_diff = candidate_diff
                            best_swap = (
                                left_team,
                                right_team,
                                left_member,
                                right_member,
                                left_total,
                                right_total,
                            )

        if best_swap:
            left_team, right_team, left_member, right_member, left_total, right_total = best_swap
            left_team["members"].remove(left_member)
            right_team["members"].remove(right_member)
            left_team["members"].append(right_member)
            right_team["members"].append(left_member)
            left_team["hap_si_total"] = left_total
            right_team["hap_si_total"] = right_total
            improved = True


def make_teams(rankings: list, num_teams: int) -> list:
    """합시 기준으로 팀 합계 편차가 작도록 num_teams개의 팀에 선수를 배분."""
    sorted_players = sorted(eligible_team_players(rankings), key=lambda x: -x["hap_si"])
    teams = [{"team_num": i + 1, "members": [], "hap_si_total": 0} for i in range(num_teams)]
    if not sorted_players:
        return teams

    max_team_size = math.ceil(len(sorted_players) / num_teams)
    for player in sorted_players:
        candidates = [team for team in teams if len(team["members"]) < max_team_size]
        team = min(candidates, key=lambda x: (x["hap_si_total"], len(x["members"]), x["team_num"]))
        team["members"].append(player)
        team["hap_si_total"] += player["hap_si"]

    _rebalance_by_swaps(teams)
    for team in teams:
        team["members"].sort(key=lambda x: -x["hap_si"])
    return teams


async def fetch_notices(spreadsheet_id: Optional[str] = None) -> list:
    try:
        rows = await _fetch_csv(settings.get_csv_url("board", spreadsheet_id))
        if not rows:
            return []
        header_index = _find_header_index(rows, NOTICE_HEADERS)
    except (httpx.HTTPError, ValueError) as exc:
        print(f"[board] 공지 탭을 사용할 수 없어 비활성화합니다: {exc}")
        return []

    headers = rows[header_index]
    items = []
    for cols in rows[header_index + 1:]:
        row = _row_to_dict(headers, cols)
        if row["내용"] and row["공개 여부"] == "1":
            items.append(NoticeItem(time=row["공지시간"], body=row["내용"]))
    return list(reversed(items))
