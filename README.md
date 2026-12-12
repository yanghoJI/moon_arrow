# 살곶이 삭회 대회 안내 페이지

"살곶이 삭회 대회" 실시간 대시보드입니다. FastAPI 서버가 Google Sheets 데이터를 가져와 캐시하고, 브라우저는 서버에서 렌더링된 HTML을 표시합니다.

## 프로젝트 구조

```
moon_arrow/
├── main.py              # FastAPI 앱, 라우터, 캐시
├── requirements.txt
├── services/
│   └── sheets.py        # Google Sheets fetch, 파싱, 정렬, 팀 구성 로직
├── static/
│   └── styles.css       # 공통 CSS
└── templates/
    ├── base.html         # 공통 레이아웃
    ├── index.html        # 메인 페이지
    ├── rank.html         # 현재 등수
    ├── board.html        # 공지 / 상황판
    ├── squad.html        # 작대 구성
    ├── team.html         # 단체팀 구성
    └── refresh.html      # 갱신 결과
```

## 개발 환경 실행 방법

### 1. Python 확인

Python 3가 설치되어 있어야 합니다.

```bash
python3 --version
```

### 2. 의존성 설치

```bash
python3 -m pip install -r requirements.txt
```

### 3. API 서버 실행

```bash
python3 main.py
```

Mac에서 장시간 실행할 때는 잠자기로 인해 자동 갱신이 멈추지 않도록 아래 명령을 권장합니다.

```bash
caffeinate -i python3 main.py
```

서버는 기본적으로 `10555` 포트에서 실행됩니다.

```text
http://127.0.0.1:10555
```

운영자 페이지:

```text
http://127.0.0.1:10555/admin
```

### 4. 서버 종료

터미널에서 아래 키를 누릅니다.

```text
Ctrl + C
```

### 5. 구글시트 설정 파일

운영자 페이지에서 구글시트 공유 주소를 저장하면 프로젝트 루트에 `sheet_config.json`이 생성됩니다.

이 파일은 로컬 실행 환경별 설정 파일이라 Git에 커밋하지 않습니다.

### 6. 주요 개발 확인 명령

```bash
python3 -m py_compile main.py services/sheets.py services/settings.py
```

```bash
curl http://127.0.0.1:10555/api/refresh
```

## 페이지

| URL | 설명 |
|-----|------|
| `/` | 메인 안내 페이지 |
| `/rank` | 현재 등수 (미시도 `-`, 0중 `0`, 총합 → 라운드 → 시수 순 정렬) |
| `/board` | 공지 / 상황판 |
| `/squad` | 작대별 구성원 |
| `/team` | 단체팀 구성 결과 |

## 관리자 API

| URL | 설명 |
|-----|------|
| `/api/refresh` | Google Sheets 전체 갱신 후 변경사항 표시 |
| `/api/team?n=팀수` | 개인전 결과 기반 스네이크 드래프트로 팀 생성 |
| `/api/team/clear` | 팀 구성 초기화 |
| `/api/sheets?url=공유주소` | Google Sheets 공유 주소 저장 후 데이터 갱신 |

### 데이터 갱신 흐름

```
GET /api/refresh
  → Google Sheets 2개 시트 동시 fetch
  → rankings / squads / notices 캐시 업데이트
  → 변경사항 목록 표시
```

### 팀 구성 흐름

```
GET /api/team?n=4
  → 캐시된 rankings 기반 스네이크 드래프트
  → 4팀으로 균등 배분 (팀 합계 최대한 동일하게)
  → /team 으로 리다이렉트
```

## 기술 스택

- **FastAPI** + **Jinja2**: 서버사이드 렌더링
- **httpx**: 비동기 Google Sheets CSV fetch
- **asyncio.gather**: 여러 시트 동시 fetch

## 데이터 소스

Google Sheets 공유 주소는 `/admin` 운영자 페이지에서 저장할 수 있습니다. 저장값은 로컬 `sheet_config.json`에 보관되며, 서버 재시작 후에도 유지됩니다.

시트 탭 이름:
- 등수/작대: `rank`
- 공지: `board`

참가자 중복 기준은 `rank` 탭의 `이름`입니다. 서버는 같은 이름이 2회 이상 나오면 `/admin`에 중복 의심 목록을 표시합니다. 시트에서는 같은 기준으로 조건부 서식이나 데이터 유효성 검사를 설정해 입력 단계에서 한 번 더 막는 방식이 좋습니다.

> 시트 수정 후 반영까지 Google CDN 딜레이가 있을 수 있습니다. `/api/refresh` 호출 후 변경사항이 없으면 잠시 후 재시도하세요.

## 과거 대회 기록 회귀 테스트

코드를 수정한 뒤 프로젝트 루트에서 `python3 -m unittest discover -s tests -v`를
실행합니다. 기본 테스트는 이름을 대체한 과거 대회 CSV 한 개를 사용해 네트워크 없이
순위별 합시, 총합과 순별 미시도(`-`)·0중(`0`) 표시를 확인합니다.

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
