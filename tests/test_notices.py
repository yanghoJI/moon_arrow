import unittest
from unittest.mock import patch

from services import sheets


class NoticeTest(unittest.IsolatedAsyncioTestCase):
    async def test_reads_notice_immediately_after_header(self):
        rows = [
            ["", "공지시간", "내용", "공개 여부"],
            ["", "9:00", "집궁례 시작", "1"],
        ]
        with patch("services.sheets._fetch_csv", return_value=rows):
            self.assertEqual(
                await sheets.fetch_notices(),
                [{"time": "9:00", "body": "집궁례 시작"}],
            )

    async def test_uses_header_names_and_keeps_only_public_notices(self):
        rows = [
            ["대회 안내"],
            ["공개 여부", "내용", "공지시간"],
            ["1", "첫 공지", "9:00"],
            ["0", "비공개 공지", "9:30"],
            ["1", "두 번째 공지", "10:00"],
            ["1"],
        ]
        with patch("services.sheets._fetch_csv", return_value=rows):
            self.assertEqual(
                await sheets.fetch_notices(),
                [
                    {"time": "10:00", "body": "두 번째 공지"},
                    {"time": "9:00", "body": "첫 공지"},
                ],
            )
