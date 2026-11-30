# 액티브 ETF 상위 5종목 · 겹침 순위

국내주식형 액티브 ETF(채권·레버리지·인버스·커버드콜·해외주식형·지수형·원자재 제외)의 비중 상위 5종목을 모으고,
여러 ETF의 상위 5위에 가장 많이 들어간 종목을 순위로 보여주는 정적 사이트입니다.

- 사이트: `docs/index.html` (GitHub Pages, `main` 브랜치 `/docs` 폴더)
- 데이터: `docs/data/latest.json`, 기준일별 `docs/data/history/YYYYMMDD.json`

## 대상 ETF
이름에 '액티브'가 들어간 국내 상장 ETF 중 채권·레버리지·인버스·커버드콜·해외주식형·원자재, 코스피/200 이름의 지수형을 뺍니다.
그리고 코스피200과 포트폴리오가 40% 이상 겹치는 ETF(종목별 min(ETF 비중, 지수 비중)의 합)는 지수 추종형으로 보고 뺍니다. 기준은 `build.py`의 `MAX_INDEX_OVERLAP`.
코스닥 액티브는 포함합니다.

## 매니저 매수 흐름 (대장주 찾기)
ETF가 보유한 **주식 수**가 늘어난 만큼을 매수로 봅니다(가격 상승으로 비중만 커진 것은 제외).
- 종목·ETF별 순매수 추정액 = 현재 평가액(운용규모 × 비중) × (1 − 이전 주식 수 / 현재 주식 수). CU 크기 변경은 자동 보정.
- 기간: 당일(최근 파일), 1주(최근 5개 파일), 1달(최근 31일). 파일 날짜 D = D-1일 장 마감까지의 매매.
- 섹터: 네이버 업종 분류. 시가총액도 네이버 (`scraper/market.py`).
- 주식 수 스냅샷: `docs/data/qty/<ETF코드>.json` (운용사 사이트의 과거 파일로 채움, `backfill.py`). 결과: `docs/data/flows.json`.
- 네이버 데이터만 있는 ETF는 과거 파일이 없어서 수집 시작일부터 쌓입니다.

## 매수 후 수익률 검증
파일 날짜 D마다 매니저 순매수(시총 대비) 상위 5종목(2개 이상 ETF가 산 종목)을 D일 종가에 샀다고 가정하고,
1·5거래일 뒤 수익률을 코스피200·코스닥150(KODEX ETF)과 비교합니다 (`scraper/backtest.py`, `docs/data/backtest.json`).
신호는 '1주 매수 상위'(최근 5개 파일)와 '당일 매수 상위'(파일 D 하나) 두 가지.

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
| 그 외 | 네이버 증권 상위 10종목 (지연 가능) |

ETF 목록은 네이버 증권 ETF 목록에서 이름에 '액티브'가 들어간 것을 걸러 씁니다.
해외 종목 ISIN은 OpenFIGI로 티커로 바꾸고 `docs/data/isin_map.json`에 캐시합니다.

## 자동 갱신 (이 Mac에서 실행)
TIGER·RISE·KODEX 사이트가 GitHub 서버(해외)의 접속을 막아서, 수집은 Mac에서 돌리고 결과만 GitHub에 올립니다.
Mac에서 도는 일반 스크립트라 Claude 토큰은 쓰지 않습니다.

- `scripts/run_update.sh`: 평일 오후 1번, 오전 1번 `build.py` 실행 후 push (launchd `com.activeetf.update`).
  처음엔 19:30·08:40, 12/2(수) 09:05에 측정 결과로 확정 (`docs/data/schedule.json`, 사이트 맨 위에 표시)
- `scripts/run_monitor.sh`: 11/30 15:30 ~ 12/2 09:00, 15분마다 운용사별 새 파일 게시 시각 기록 (파일 날짜 표기가 운용사마다 달라서, 파일 내용이 바뀐 시점으로 판단)
  (launchd `com.activeetf.monitor`, `docs/data/publish_log.csv`). 요약 `python3 monitor.py --report`
- `scripts/finalize.sh` → `scripts/finalize_schedule.py`: 12/2 09:05 한 번 실행. 갱신 시각 확정, 측정 종료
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
