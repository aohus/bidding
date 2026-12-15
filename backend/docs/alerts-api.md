# 알림 API (개인 서버 연동)

이 서버는 알림을 **발송하지 않는다**. 알릴 대상만 계산해 두고, 사용자의 개인 서버가
API 키로 아래 API를 주기적으로 호출해 메일·메신저 등으로 직접 보낸다.

| 알림                               | API                           | 방식                              |
| ---------------------------------- | ----------------------------- | --------------------------------- |
| 내 조건에 맞는 신규 공고           | `GET /alerts/new-bids`        | 커서 (한 번 받은 건 다시 안 나옴) |
| 투찰 안 한 북마크 마감 D-1 / D-day | `GET /alerts/deadlines`       | 무상태 (기준일로 조회)            |
| 투찰완료 북마크 개찰결과           | `GET /alerts/opening-results` | 커서                              |

운영 URL 은 Traefik 이 `/server` 프리픽스를 제거하므로 `https://<도메인>/server/alerts/...` 이다.

## 1. 준비

1. 웹 **정보수정 → 알림 API 키** 에서 키 발급 (`bk_...`, 발급 시 한 번만 표시). 최대 5개, 언제든 폐기 가능.
2. 신규공고 알림을 받을 **저장된 검색 조건** 에서 🔔 → "알림 받기" 를 켜고 필요하면 개인 규칙 입력.
   알림을 켠 시각 이후 수집된 공고만 대상이다.
3. 개찰결과 알림의 "내 순위" 는 정보수정의 **사업자등록번호** 로 찾는다.

모든 요청에 `X-API-Key: bk_...` 헤더가 필요하다. 키가 없거나 폐기됐으면 `401`,
사용자당 분당 60회를 넘으면 `429`. 잘못된 키 시도가 서버 전체에서 분당 60회를 넘으면
1분간 모든 키 인증이 `429` 가 되므로, `429` 는 잠시 후 재시도한다.

## 2. 커서 사용법 (new-bids, opening-results)

```
첫 호출:   GET /alerts/new-bids?since=2026-12-15T00:00:00+09:00   (since 생략 시 24시간 전, 최대 30일 전)
응답:      { "items": [...], "next_cursor": "WzQyXQ", "has_more": false }
다음 호출: GET /alerts/new-bids?cursor=WzQyXQ
```

- `next_cursor` 를 저장해 두고 다음 호출에 그대로 넘긴다. 결과가 없으면 받은 커서가 그대로 돌아온다
  (커서 없이 호출해 결과가 없으면 `null`). **마지막으로 받은 null 이 아닌 커서를 계속 유지**하고,
  커서를 버리고 `since` 로 다시 시작하지 않는다 — 그 사이 구간이 중복되거나 빠질 수 있다.
- `has_more: true` 면 바로 이어서 한 번 더 호출한다 (`limit` 기본 100, 최대 200).
- 기록된 지 60초가 안 된 항목은 다음 호출로 미뤄진다 (동시 기록 중 누락 방지).
- 커서가 손상되면 `422`. 이때는 `since` 로 다시 시작한다.

## 3. API

### GET /alerts/new-bids

알림 켜진 저장검색에 새로 매칭된 공고. 같은 공고가 두 검색에 맞으면 검색별로 1건씩 나온다.

```json
{
  "items": [
    {
      "search_id": "…",
      "search_name": "경기 조경",
      "matched_at": "2026-12-15T03:10:00Z",
      "doc_check": "passed",
      "bid": {
        "bid_ntce_no": "R26BK01900661",
        "bid_ntce_ord": "000",
        "bid_ntce_nm": "…",
        "ntce_instt_nm": "…",
        "dminstt_nm": "…",
        "presmpt_prce": 172582100,
        "main_cnsty_nm": "조경식재공사",
        "rgst_dt": "202612141030",
        "bid_close_dt": "202612181000",
        "openg_dt": "202612181100",
        "detail_url": "https://www.g2b.go.kr/…"
      }
    }
  ],
  "next_cursor": "WzQyXQ",
  "has_more": false
}
```

`doc_check`: `null` 본문 규칙 없음 / `"passed"` 공고문 확인 후 통과 /
`"unverified"` 공고문을 확인하지 못함 (첨부 없음·암호화·스캔본·6시간 내 미확인). 미확인 공고를
조용히 빼지 않고 표시해서 보낸다.

### GET /alerts/deadlines?date=YYYYMMDD

투찰완료가 아닌 북마크 중 마감이 `date`(기본 오늘, KST) 당일(`d_day: 0`) 또는 다음날(`d_day: 1`)인 공고.
이미 마감 시각이 지난 공고는 빠진다. 무상태이므로 하루 한두 번(예: 08:00, 17:00) 호출하면 된다.

```json
{ "date": "20261215",
  "items": [ { "d_day": 0, "bookmark_id": "…", "notes": "메모", "bid": { … } } ] }
```

### GET /alerts/opening-results

투찰완료(`bid_completed`) 북마크 중 개찰결과가 새로 확보된 공고. 결과가 먼저 확보돼 있던 공고를
나중에 투찰완료로 바꾸면, 바꾼 시점에 알림 대상이 된다.

```json
{ "items": [ {
    "bookmark_id": "…", "result_at": "2026-12-15T05:00:00Z",
    "my_rank": 2, "is_winner": false, "my_bid_price": "95000000", "my_bid_rate": "88.2",
    "total_bidders": 31, "winning_bid_price": "90000000", "winning_bid_rate": "87.1",
    "bid": { … } } ],
  "next_cursor": "…", "has_more": false }
```

`my_rank`: 사업자번호 미등록·미참여면 `null`, 음수는 순위가 없는 업체 중 추정 위치.

## 4. 신규공고 조건 (저장검색별)

알림은 **저장검색의 검색 조건 전체**(지역·업종·주력분야·부공종·가격·지역 옵션 등)에
아래 개인 규칙을 더해 매칭한다.

### 검색 조건의 업종 세부 (검색 화면과 동일)

| 입력 | 의미 | 예 |
| ---- | ---- | -- |
| 업종명 | 면허제한 업종에 포함된 공고만 | `조경식재ㆍ시설물공사업`, `나무병원` |
| 주력분야 | 업종의 면허 주력분야가 이 값이거나 **주력분야 지정이 없는** 공고 | `조경식재공사` |
| 부공종 | 부공종 업종에 이 값이 있는 공고 (업종명과 함께 쓰면 둘 다 만족) | `조경식재ㆍ시설물공사업` |
| 공동도급 의무지역 내 지역 포함만 | 의무지역이 없는 공고 + 의무지역에 내 소재지가 있는 공고 | (체크) |

업종명은 2022 개편으로 통합돼 있어(예: 조경식재+조경시설물설치 → `조경식재ㆍ시설물공사업`)
업종만으로는 식재/시설물을 구분할 수 없다. 구분은 **주력분야**(`[1^조경식재공사]`)로 한다.

예: 업종명 `조경식재ㆍ시설물공사업`, `나무병원` + 주력분야 `조경식재공사`
→ 조경식재ㆍ시설물공사업(주력분야 미지정) / 조경식재ㆍ시설물공사업+조경식재공사 / 나무병원 은 포함,
  주력분야가 조경시설물설치공사뿐인 공고는 제외.

### 개인 규칙 (알림 전용)

| 규칙 | 의미 | 예 |
| ---- | ---- | -- |
| 지역의무공동도급 허용 지역 | 지역의무공동도급 공고는 의무지역이 이 지역으로 시작할 때만 통과. 해당 없는 공고는 통과 | `경기` |
| 주공종 포함 / 업종 포함 | 둘 중 하나라도 입력하면, 주공종이 맞거나 **면허제한 업종**이 맞는 공고만 통과 | `조경식재ㆍ시설물공사업` / `조경` |
| 주공종 제외 | 주공종이 맞으면 제외 (포함보다 우선) | `토목공사업` |
| 공고문 본문 제외 키워드 | 입찰공고문 파일(HWP/HWPX/PDF) 본문에 있으면 제외. 공백은 무시하고 비교 | `사전조사`, `실태조사` |

모두 부분일치(대소문자 무시)다. 주공종 값도 통합 업종명(`조경식재ㆍ시설물공사업`)이므로
식재/시설물 구분에는 쓸 수 없다 — 검색 조건의 주력분야를 쓴다.

## 5. 서버 측 잡과 설정

`app/services/alert_scheduler.py` 가 10분마다 실행한다.

| 설정                              | 기본    | 내용                                                                                                        |
| --------------------------------- | ------- | ----------------------------------------------------------------------------------------------------------- |
| `ENABLE_ALERT_MATCHER`            | `true`  | 신규공고 매칭 (DB만 사용)                                                                                   |
| `ENABLE_OPENING_RESULT_COLLECTOR` | `false` | 개찰 시각이 지난 투찰완료 북마크의 개찰결과 수집 (나라장터 API, 실행당 30건)                                |
| `ENABLE_BID_DOC_SCAN`             | `false` | 본문 규칙이 있는 검색 후보의 공고문 다운로드·추출 (`https://www.g2b.go.kr` 만, 20MB·90초 상한, 실행당 20건) |

개찰결과 알림과 본문 규칙을 쓰려면 두 `false` 설정을 켠다.

신규공고는 공고 행과 지역·면허·공동도급 데이터가 따로 저장되므로, 동기화 윈도우가 마킹된
(=부속 데이터 수집 완료) 공고만 평가한다. 마킹이 6시간(공동도급 규칙은 24시간) 넘게 없으면
있는 데이터로 평가한다. 매칭되지 않은 공고는 7일 동안 매 주기 다시 평가되므로 늦게 들어온
데이터 때문에 누락되지 않는다.

공고문은 외부 파일이므로 추출은 문서마다 별도 프로세스(`extract_worker`, CPU 60초·메모리 1GB
rlimit, 60초 초과 시 kill)에서 실행한다. 추출하지 못한 공고는 `doc_check: "unverified"` 로 나간다.

## 6. 개인 서버 예시 (Python)

```python
import json, pathlib, httpx

BASE = "https://<도메인>/server"
HEADERS = {"X-API-Key": "bk_..."}
STATE = pathlib.Path("alert_state.json")

def poll(path: str, key: str, state: dict) -> list[dict]:
    items = []
    params = {"cursor": state[key]} if state.get(key) else {}
    while True:
        r = httpx.get(f"{BASE}{path}", headers=HEADERS, params=params, timeout=30)
        r.raise_for_status()
        body = r.json()
        items += body["items"]
        if body["next_cursor"]:
            state[key] = body["next_cursor"]
        if not body["has_more"]:
            return items
        params = {"cursor": body["next_cursor"]}

state = json.loads(STATE.read_text()) if STATE.exists() else {}
for bid in poll("/alerts/new-bids", "new_bids", state):
    send(f"[신규] {bid['search_name']} · {bid['bid']['bid_ntce_nm']}")      # send = 내 메신저
for res in poll("/alerts/opening-results", "opening", state):
    send(f"[개찰] {res['bid']['bid_ntce_nm']} · 내 순위 {res['my_rank']}")
STATE.write_text(json.dumps(state))   # 발송 성공 후에 커서를 저장해야 실패 시 재전송된다
```

마감 알림은 cron 으로 하루 한 번 `GET /alerts/deadlines` 를 호출해 보낸다.
