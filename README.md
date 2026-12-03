# 액티브 ETF 상위 5종목 · 겹침 순위

국내주식형 액티브 ETF(채권·레버리지·인버스·커버드콜·해외주식형·지수형·원자재 제외)의 비중 상위 5종목을 모으고,
여러 ETF의 상위 5위에 가장 많이 들어간 종목을 순위로 보여주는 정적 사이트입니다.

- 사이트: `docs/index.html` (GitHub Pages, `main` 브랜치 `/docs` 폴더)
- 데이터: `docs/data/latest.json`, 기준일별 `docs/data/history/YYYYMMDD.json`

## 대상 ETF
이름에 '액티브'가 들어간 국내 상장 ETF 중 채권·레버리지·인버스·커버드콜·해외주식형·원자재, 코스피/200 이름의 지수형을 뺍니다.
그리고 코스피200과 포트폴리오가 40% 이상 겹치는 ETF(종목별 min(ETF 비중, 지수 비중)의 합)는 지수 추종형으로 보고 뺍니다. 기준은 `build.py`의 `MAX_INDEX_OVERLAP`.
코스닥 액티브는 포함합니다.

## 화면: 액티브 매니저 따라가기
- 매수 기준 시작일·기간(1/2/3주)을 고르면, 그 기간에 매니저들이 시총 대비 많이 산 종목과 그 기간 주가,
  그리고 그 뒤 매니저가 계속 사는지/줄이는지와 그 뒤 주가를 보여줌. 섹터(네이버 업종) 여러 개 선택 가능.
- 맨 위 세 묶음: 따라갈 후보(매수→상승→계속 매수), 정리 신호(매수→상승→축소), 먼저 사는 중(매수했지만 아직 미상승).
- 매수 = ETF 보유 **주식 수** 증가. 금액 = 늘어난 주식 수 × 현재 평가액(운용규모 × 비중) 추정. 매매일 기준.
- 데이터: `docs/data/daily.json` (종목×ETF×매매일 순매수 + 일별 종가). 계산은 브라우저에서 함.
- 주식 수 스냅샷: `docs/data/qty/<ETF코드>.json` (`backfill.py`로 운용사 과거 파일 채움).

## 순위 규칙
**시총 대비 매입 (기본)**: 액티브 ETF 운용규모 × 종목 비중을 모두 더한 추정 매입액 ÷ 종목 시가총액. 2개 이상 ETF의 상위 5위에 든 종목만 (`MIN_TOP5_FOR_MCAP`).

**편입 ETF 수**:
1. ETF마다 현금·선물·다른 ETF·해외종목을 뺀 비중 상위 5개 국내 주식
2. 그 종목을 상위 5위에 담은 ETF 수가 많은 순
3. 같으면 그 ETF들의 비중 합계가 큰 순

## 데이터 출처
| 운용사 | 출처 |
|---|---|
| KODEX, KoAct, TIGER, ACE, RISE, SOL, TIME | 각 운용사 홈페이지 구성종목(PDF) |
| 그 외 (UNICORN, DS, DAISHIN, PLUS, MIDAS 등) | FunETF 거래소 구성종목 파일 (전체 종목, 과거 날짜 가능). 운용사 사이트 실패 시에도 대체 |
| 최후 대체 | 네이버 증권 상위 10종목 (매수 계산에는 쓰지 않음) |

ETF 목록은 네이버 증권 ETF 목록에서 이름에 '액티브'가 들어간 것을 걸러 씁니다.
해외 종목 ISIN은 OpenFIGI로 티커로 바꾸고 `docs/data/isin_map.json`에 캐시합니다.

## 자동 갱신 (이 Mac에서 실행)
TIGER·RISE·KODEX 사이트가 GitHub 서버(해외)의 접속을 막아서, 수집은 Mac에서 돌리고 결과만 GitHub에 올립니다.
Mac에서 도는 일반 스크립트라 Claude 토큰은 쓰지 않습니다.

- `scripts/run_update.sh`: 평일 오전 8시 30분 `build.py` 실행 후 push (launchd `com.activeetf.update`). 전날 매매 결과 반영
- `scripts/run_monitor.sh`: 11/30 15:30 ~ 12/2 09:00, 15분마다 운용사별 새 파일 게시 시각 기록 (파일 날짜 표기가 운용사마다 달라서, 파일 내용이 바뀐 시점으로 판단)
  (launchd `com.activeetf.monitor`, `docs/data/publish_log.csv`). 요약 `python3 monitor.py --report`
- `scripts/check_requests.sh`: 5분마다, 사이트의 '지금 업데이트 요청' 버튼으로 저장소 주인이 연 "update" 이슈가 있으면 업데이트 후 이슈를 닫음 (launchd `com.activeetf.requests`)
- `scripts/recheck.sh`: 4시간마다, 운용사 사이트 접속 실패로 네이버 데이터로 대체 중인 ETF가 있으면 재시도
- 로그: `logs/`. 예약 설정: `~/Library/LaunchAgents/com.activeetf.*.plist`
- 코스피200 기준 데이터를 못 받으면 사이트를 갱신하지 않고 이전 데이터를 둡니다.

## 로컬 실행
```bash
python3 build.py
python3 -m http.server -d docs 8000
```
외부 패키지 없이 Python 표준 라이브러리만 씁니다.

## 외국인 수급 (supply.html)

코스피 종가와 외국인 순매수 누적 차트: 현물(코스피+코스닥), 코스피200 선물, 주식선물, 코스피200 콜/풋 (모두 억원).
- 현물·코스피: 다음 증권 (로그인 불필요)
- 선물·옵션: 한국거래소 정보데이터시스템. 로그인 계정은 맥 키체인 항목 `krx-data`에서 읽음 (`scraper/krx.py`)
- `scripts/run_supply.sh`: launchd `com.activeetf.supply`가 평일 16:00, 18:30에 실행 (맥이 꺼져 있었으면 켜질 때 scripts/catchup.sh가 바로 실행). 업데이트 버튼으로도 실행
