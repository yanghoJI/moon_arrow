import csv
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from services import settings, sheets

FIXTURES = Path(__file__).with_name("fixtures")


def ranking_snapshot(rankings, group=None):
    return [
        {
            "hap_si": item["hap_si"],
            "total": item["total"],
            "rounds": [
                item["first_round_display"],
                item["second_round_display"],
                item["third_round_display"],
            ],
        }
        for item in sheets.ranked_items(rankings, group)
    ]


class HistoricalResultsTest(unittest.IsolatedAsyncioTestCase):
    async def test_registered_historical_results(self):
        case = json.loads((FIXTURES / "historical-results.json").read_text(encoding="utf-8"))
        spreadsheet_id = settings.parse_spreadsheet_id(case["sheet_url"])
        if os.environ.get("MOON_ARROW_HISTORICAL_LIVE") == "1":
            rankings, _ = await sheets.fetch_rank_sheet(spreadsheet_id)
        else:
            with (FIXTURES / case["csv"]).open(encoding="utf-8", newline="") as file:
                rows = list(csv.reader(file))
            with patch("services.sheets._fetch_csv", return_value=rows):
                rankings, _ = await sheets.fetch_rank_sheet(spreadsheet_id)
        self.assertEqual(ranking_snapshot(rankings), case["rankings"])


    async def test_scores_and_rank_order(self):
        headers = "작대,이름,그룹,덤,합시,총합,1순 합,2순 합,3순 합".split(",")
        headers += [f"{round_num}-{shot}" for round_num in range(1, 4) for shot in range(1, 6)]
        rows = [
            headers,
            ["1", "가", "개량궁", "0", "1", "1", "1", "0", "0"] + ["1"] + [""] * 4 + ["0"] * 5 + [""] * 5,
            ["1", "나", "각궁", "0", "2", "2", "2", "", ""] + ["1", "1"] + [""] * 13,
            ["1", "다", "-", "0", "3", "3", "3", "", ""] + ["1", "1", "1"] + [""] * 12,
            ["1", "라", "자불", "0", "4", "4", "4", "", ""] + ["1"] * 4 + [""] * 11,
        ]
        with patch("services.sheets._fetch_csv", return_value=rows):
            rankings, squads = await sheets.fetch_rank_sheet("fixture")

        self.assertEqual(sheets.available_groups(rankings), ["각궁", "개량궁"])
        self.assertEqual({item["name"] for item in sheets.eligible_team_players(rankings)}, {"가", "나"})
        self.assertEqual(
            {member["name"] for member in squads[0]["members"] if member["is_sit_out"]},
            {"다", "라"},
        )

        self.assertEqual(
            ranking_snapshot(rankings),
            [
                {"hap_si": 2, "total": 2, "rounds": ["2", "-", "-"]},
                {"hap_si": 1, "total": 1, "rounds": ["1", "0", "-"]},
            ],
        )

    async def test_live_historical_results(self):
        case_path = os.environ.get("MOON_ARROW_HISTORICAL_CASE")
        if not case_path:
            self.skipTest("MOON_ARROW_HISTORICAL_CASE에 과거 대회 검증 파일을 지정하세요.")

        case = json.loads(Path(case_path).read_text(encoding="utf-8"))
        expected = case["rankings"]
        self.assertIsInstance(expected, list)
        self.assertTrue(expected, "검증할 순위별 기대값을 한 건 이상 입력하세요.")

        spreadsheet_id = settings.parse_spreadsheet_id(case["sheet_url"])
        rankings, _ = await sheets.fetch_rank_sheet(spreadsheet_id)
        self.assertEqual(ranking_snapshot(rankings, case.get("group")), expected)
