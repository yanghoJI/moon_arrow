import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
from urllib.parse import urlencode
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from services import settings, sheets

REFRESH_INTERVAL_SECONDS = 10

cache: dict = {
    "rankings": [],
    "notices": [],
    "squads": [],
    "teams": [],
    "num_teams": 0,
    "team_diff": 0,
    "last_updated": None,
    "last_error": None,
}

refresh_lock = asyncio.Lock()


async def _refresh_cache():
    async with refresh_lock:
        try:
            (rankings, squads), notices = await asyncio.gather(
                sheets.fetch_rank_sheet(),
                sheets.fetch_notices(),
            )
        except Exception as exc:
            cache["last_error"] = str(exc)
            print(f"[cache] 갱신 실패: {cache['last_error']}")
            return False

        _update_cache(rankings, squads, notices)
        print(f"[cache] 갱신 완료: {cache['last_updated']}")
        return True


def _update_cache(rankings, squads, notices):
    cache.update(
        rankings=rankings,
        squads=squads,
        notices=notices,
        last_updated=datetime.now().strftime("%H:%M:%S"),
        last_error=None,
    )


async def _auto_refresh_cache():
    while True:
        await asyncio.sleep(REFRESH_INTERVAL_SECONDS)
        await _refresh_cache()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await _refresh_cache()
    refresh_task = asyncio.create_task(_auto_refresh_cache())
    try:
        yield
    finally:
        refresh_task.cancel()
        try:
            await refresh_task
        except asyncio.CancelledError:
            pass


app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static", check_dir=False), name="static")
templates = Jinja2Templates(directory="templates")


def _safe_home_url(home: str) -> str:
    return "/admin" if home == "/admin" else "/"


def _diff(old_cache: dict) -> tuple:
    rank_changes = []
    notice_changes = []
    squad_changes = []

    # 등수 비교
    old_ranks = {r["name"]: r for r in old_cache["rankings"]}
    new_ranks = {r["name"]: r for r in cache["rankings"]}
    for name in new_ranks:
        if name not in old_ranks:
            rank_changes.append({"type": "added", "msg": f"+ 새 참가자: {name}"})
    for name in old_ranks:
        if name not in new_ranks:
            rank_changes.append({"type": "removed", "msg": f"- 참가자 제거: {name}"})
    for name in old_ranks:
        if name in new_ranks:
            o, n = old_ranks[name], new_ranks[name]
            if o["total"] != n["total"]:
                rank_changes.append({"type": "updated",
                    "msg": f"~ {name}: 총합 {o['total']} → {n['total']}"})

    # 공지 비교
    old_notices = {(n["time"], n["body"]) for n in old_cache["notices"]}
    new_notices = {(n["time"], n["body"]) for n in cache["notices"]}
    for time, body in new_notices - old_notices:
        preview = body[:40] + ("..." if len(body) > 40 else "")
        notice_changes.append({"type": "added", "msg": f"+ ({time}) {preview}"})
    for time, body in old_notices - new_notices:
        preview = body[:40] + ("..." if len(body) > 40 else "")
        notice_changes.append({"type": "removed", "msg": f"- ({time}) {preview}"})

    # 작대 비교
    old_squads = {s["squad_num"]: _squad_member_names(s) for s in old_cache["squads"]}
    new_squads = {s["squad_num"]: _squad_member_names(s) for s in cache["squads"]}
    for squad_num in sorted(set(old_squads) | set(new_squads), key=lambda k: int(k) if k.isdigit() else 0):
        added = new_squads.get(squad_num, set()) - old_squads.get(squad_num, set())
        removed = old_squads.get(squad_num, set()) - new_squads.get(squad_num, set())
        for m in sorted(added):
            squad_changes.append({"type": "added", "msg": f"+ 작대 {squad_num}: {m}"})
        for m in sorted(removed):
            squad_changes.append({"type": "removed", "msg": f"- 작대 {squad_num}: {m}"})

    return rank_changes, notice_changes, squad_changes


def _squad_member_names(squad: dict) -> set:
    names = set()
    for member in squad["members"]:
        if isinstance(member, dict):
            names.add(member["name"])
        else:
            names.add(member)
    return names


@app.get("/api/refresh")
async def api_refresh(request: Request, home: str = "/"):
    home_url = _safe_home_url(home)
    old_cache = {
        "rankings": list(cache["rankings"]),
        "notices": list(cache["notices"]),
        "squads": list(cache["squads"]),
    }
    await _refresh_cache()
    rank_changes, notice_changes, squad_changes = _diff(old_cache)
    return templates.TemplateResponse("refresh.html", {
        "request": request,
        "updated_at": cache["last_updated"],
        "last_error": cache["last_error"],
        "rank_changes": rank_changes,
        "notice_changes": notice_changes,
        "squad_changes": squad_changes,
        "home_url": home_url,
    })


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/admin", response_class=HTMLResponse)
async def admin(request: Request):
    history = settings.sheet_history()
    current_sheet = next(entry for entry in history if entry["active"])
    if not current_sheet["title"]:
        current_sheet["title"] = await sheets.fetch_document_title(current_sheet["spreadsheet_id"])
    eligible_count = len(sheets.eligible_team_players(cache["rankings"]))
    sit_out_count = len([item for item in cache["rankings"] if item.get("is_sit_out")])
    duplicate_participants = sheets.duplicate_participants(cache["rankings"])
    return templates.TemplateResponse("admin.html", {
        "request": request,
        "participant_count": len(cache["rankings"]),
        "eligible_count": eligible_count,
        "sit_out_count": sit_out_count,
        "duplicate_count": len(duplicate_participants),
        "duplicate_participants": duplicate_participants,
        "notice_count": len(cache["notices"]),
        "squad_count": len(cache["squads"]),
        "team_count": cache["num_teams"],
        "team_diff": cache["team_diff"],
        "last_updated": cache["last_updated"],
        "last_error": cache["last_error"],
        "refresh_interval": REFRESH_INTERVAL_SECONDS,
        "spreadsheet_url": current_sheet["url"],
        "sheet_history": history,
        "sheet_saved": request.query_params.get("sheet_saved"),
        "sheet_error": request.query_params.get("sheet_error"),
    })


@app.get("/api/sheets")
async def api_sheets(url: str):
    try:
        spreadsheet_id = settings.parse_spreadsheet_id(url)
        async with refresh_lock:
            current_sheet = next(entry for entry in settings.sheet_history() if entry["active"])
            current_id = current_sheet["spreadsheet_id"]
            (rankings, squads), notices, document_title = await asyncio.gather(
                sheets.fetch_rank_sheet(spreadsheet_id),
                sheets.fetch_notices(spreadsheet_id),
                sheets.fetch_document_title(spreadsheet_id),
            )
            previous_title = current_sheet["title"]
            if current_id != spreadsheet_id and not previous_title:
                previous_title = await sheets.fetch_document_title(current_id)
            settings.save_spreadsheet_id(spreadsheet_id, document_title, previous_title)
            _update_cache(rankings, squads, notices)
            if current_id != spreadsheet_id:
                cache.update(teams=[], num_teams=0, team_diff=0)
    except Exception as exc:
        query = urlencode({"sheet_error": str(exc)})
        return RedirectResponse(url=f"/admin?{query}", status_code=303)

    return RedirectResponse(url="/admin?sheet_saved=1", status_code=303)


@app.get("/admin/draw", response_class=HTMLResponse)
async def draw(request: Request):
    squads = {}
    for participant in cache["rankings"]:
        squads.setdefault(participant["squad_num"], []).append(participant)
    return templates.TemplateResponse("draw.html", {
        "request": request,
        "squads": squads,
    })


@app.get("/rank", response_class=HTMLResponse)
async def rank(request: Request, group: Optional[str] = None):
    groups = sheets.available_groups(cache["rankings"])
    selected_group = group if group in groups else None
    return templates.TemplateResponse("rank.html", {
        "request": request,
        "rankings": sheets.ranked_items(cache["rankings"], selected_group),
        "groups": groups,
        "selected_group": selected_group,
        "last_updated": cache["last_updated"],
    })


@app.get("/board", response_class=HTMLResponse)
async def board(request: Request):
    return templates.TemplateResponse("board.html", {
        "request": request,
        "notices": cache["notices"],
        "last_updated": cache["last_updated"],
    })


@app.get("/api/team/clear")
async def api_team_clear(home: str = "/"):
    home_url = _safe_home_url(home)
    cache["teams"] = []
    cache["num_teams"] = 0
    cache["team_diff"] = 0
    return RedirectResponse(url=f"/team?{urlencode({'home': home_url})}", status_code=303)


@app.get("/api/team")
async def api_team(n: int = 2, home: str = "/"):
    home_url = _safe_home_url(home)
    player_count = len(sheets.eligible_team_players(cache["rankings"]))
    n = max(2, min(n, player_count or 2))
    cache["teams"] = sheets.make_teams(cache["rankings"], n)
    cache["num_teams"] = n
    cache["team_diff"] = sheets.team_score_diff(cache["teams"])
    return RedirectResponse(url=f"/team?{urlencode({'home': home_url})}", status_code=303)


@app.get("/team", response_class=HTMLResponse)
async def team(request: Request, home: str = "/"):
    home_url = _safe_home_url(home)
    return templates.TemplateResponse("team.html", {
        "request": request,
        "teams": cache["teams"],
        "num_teams": cache["num_teams"],
        "team_diff": cache["team_diff"],
        "last_updated": cache["last_updated"],
        "home_url": home_url,
    })


@app.get("/squad", response_class=HTMLResponse)
async def squad(request: Request):
    return templates.TemplateResponse("squad.html", {
        "request": request,
        "squads": cache["squads"],
        "last_updated": cache["last_updated"],
    })


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=10555, reload=True)
