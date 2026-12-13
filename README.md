# 살곶이 삭회 대회 안내 페이지

Google Sheets의 대회 기록을 읽어 순위, 공지, 작대와 단체팀을 보여주는 FastAPI 대시보드입니다. 대회 진행 절차는 [운영 매뉴얼](user_manual.md)을 참고하세요.

## 실행

프로젝트 루트에서 Python 3로 실행합니다.

```bash
python3 -m pip install -r requirements.txt
python3 main.py
```

기본 포트는 `10555`입니다. 같은 컴퓨터에서는 [참가자 화면](http://127.0.0.1:10555/)과 [운영자 화면](http://127.0.0.1:10555/admin)으로 접속합니다. 서버를 종료하려면 터미널에서 `Ctrl+C`를 누릅니다. Mac에서 장시간 운영할 때는 `caffeinate -i python3 main.py`로 실행할 수 있습니다.

## 화면

| 경로 | 기능 |
|---|---|
| `/` | 대회 안내 및 참가자 화면 메뉴 |
| `/rank` | 현재 순위, 그룹 필터, 순별 점수 |
| `/board` | 공개 공지 |
| `/squad` | 작대별 참가자 |
| `/team` | 단체팀 배정 결과와 팀 간 점수 차이 |
| `/admin` | 데이터 갱신, 시트 전환 이력, 중복 확인, 팀 배정 |
| `/admin/draw` | 작대별 참가자 선택과 룰렛 추첨 |

## 데이터와 운영 설정

- `rank` 탭에서 순위와 작대를 읽고, 선택 사항인 `board` 탭에서 공개 공지를 읽습니다. 두 탭 모두 열 이름을 기준으로 파싱합니다.
- 서버는 시작 시 데이터를 불러온 뒤 10초 간격으로 갱신합니다. 브라우저 화면은 새로고침하거나 운영자 페이지의 **데이터 갱신**을 누르면 최신 데이터를 확인할 수 있습니다.
- 운영자 페이지에서 적용한 시트와 사용 이력은 프로젝트 루트의 `sheet_config.json`에 저장됩니다. 이 파일은 Git에서 제외되므로 운영 환경을 옮길 때 이력도 가져가려면 파일을 함께 복사합니다.
- 그룹에 `자불` 또는 `-`를 입력하면 순위와 단체팀 배정에서 제외됩니다.
- 단체팀은 자불을 제외한 참가자를 합시가 높은 순서로 배정합니다. 팀별 인원 상한 안에서 합시 합계가 낮은 팀에 먼저 넣고, 이후 참가자를 교환해 팀 간 합계 차이를 줄입니다. 결과는 메모리에 저장되며 서버 재시작이나 운영 시트 전환 시 초기화됩니다.

## 코드 구성

| 경로 | 역할 |
|---|---|
| `main.py` | 페이지 및 API 라우트, 자동 갱신, 메모리 캐시 |
| `services/sheets.py` | 시트 조회와 파싱, 순위 계산, 팀 배정 |
| `services/settings.py` | 현재 운영 시트와 사용 이력 저장 |
| `templates/` | Jinja2 화면 |
| `static/` | 공통 스타일과 브라우저 룰렛 스크립트 |
| `tests/` | 순위와 공지 파싱 회귀 테스트 |

운영 화면은 수동 갱신에 `/api/refresh`, 시트 적용에 `/api/sheets?url=...`, 팀 생성에 `/api/team?n=...`, 팀 초기화에 `/api/team/clear`를 사용합니다.

## 회귀 테스트

코드를 수정한 뒤 프로젝트 루트에서 `python3 -m unittest discover -s tests -v`를
실행합니다. 기본 테스트는 네트워크 없이 대표 대회 CSV 한 개의 순위별 합시·총합·순별 표시와 공지 파싱을 검증합니다.

등록된 과거 대회 시트의 최신 값과 기대값을 비교하려면 다음을 실행합니다.

```bash
MOON_ARROW_HISTORICAL_LIVE=1 python3 -m unittest discover -s tests -v
```

등록 내역에 없는 대회를 별도로 확인하려면 Google 로그인 없이 조회 가능한 공유 링크와
확정 결과를 아래 형식의 JSON 파일에 저장합니다. `rankings`에는 상위 순위부터
검증 대상 참가자 전체를 기입합니다. 다음은 참가자가 한 명인 예시입니다.

```json
{
  "sheet_url": "https://docs.google.com/spreadsheets/d/SPREADSHEET_ID/edit",
  "rankings": [
    {"hap_si": 7, "total": 8, "rounds": ["3", "4", "0"]}
  ]
}
```

특정 그룹만 검증하려면 최상위에 `"group": "각궁"`을 추가합니다.
기대값은 확정된 대회 결과에서 확인해 입력합니다. 테스트는 실제 `rank` 탭을
읽어 순위별 수치와 전체 행 수를 비교하며, 운영 시트 설정을 변경하지 않습니다.

```bash
MOON_ARROW_HISTORICAL_CASE=/path/to/historical-results.json python3 -m unittest discover -s tests -v
```
