# KALMAN AI — 연구·모의 투자 플랫폼 (web app)

`research/kalman_crypto` 연구 결과와 Upbit 공개 시세를 한 화면에서 보는 반응형 웹앱.
**연구·모의 전용**: 거래소 주문 API, API 키 입력, 실거래 연결이 없습니다.

| 화면 | 경로 | 데이터 |
|---|---|---|
| Dashboard | `/` | 모의 계좌 + 실시간 시장 요약 + 전략 비교 |
| Market Radar | `/radar` | Upbit 시간봉·호가 (동시 급락 비율, 사건 경과, BTC 주도, 회복 진행률, 스프레드) |
| AI Signal | `/signal?coin=BTC` | 실시간 근거 + G123/G125/G133 과거 통계 + 엔진 점수(Drive) |
| Grid Manager | `/grid` | G2·G3 그리드 트래커(순손익, 90일 목표, 낙폭, 보유 계단), 모의 재고, 그리드 설계 도구, 72h 초과 진단(G145), 주문 이력(G125) |
| Capital Manager | `/capital` | 예약 버퍼 시뮬레이터(G153), 현금 부족 시간봉(G150), 기회비용(G137) |
| Risk Manager | `/risk` | P0/P1 통제 상태, 사건 집중도(G129) |
| Research Lab | `/research` | 과거 최고 vs 독립 평가, Parameter Matrix(G131), 사건 손익(G154), 모델·과제 레지스트리 |
| Performance | `/performance` | 450/180일 비교, 사건 제외 재실행, 미래 독립 모의 운용(분리) |
| Alert Center | `/alerts` | 시장·위험·시스템·연구 알림 |
| System Monitor | `/system` | 데이터 수신, Drive 연결, 기능 영역 현황 |

JSON API: `/api/market`, `/api/snapshot`, `/api/health`.

## 데이터 흐름

```
research/kalman_crypto (GitHub)  ──build-snapshot──▶  app/data/snapshot.json  (커밋, 기본값)
                                                      └─ 업로드 ─▶ Google Drive "KALMAN App Data"/kalman_snapshot.json
Paper engine (실행 서버, 미구축) ──────────────────▶  Drive "KALMAN App Data"/kalman_paper_state.json
Upbit 공개 API ─────────────────────────────────────▶  앱이 직접 조회 (캐시 15–120초)
```

앱은 Drive의 두 파일을 **링크 공유(보기 전용)** 로 파일 ID를 통해 비밀키 없이 읽고, 실패하면 저장소 스냅샷을 씁니다. 파일 ID는 `src/lib/drive.ts`에 기본값이 있고 `KALMAN_DRIVE_SNAPSHOT_ID` / `KALMAN_DRIVE_PAPER_ID`로 바꿀 수 있습니다. 엔진은 파일을 새로 만들지 말고 **같은 파일의 내용을 덮어써야** ID가 유지됩니다. 링크를 아는 사람은 누구나 이 파일을 볼 수 있다는 점에 유의하세요.

### Drive 파일 규격

- `kalman_snapshot.json` — `npm run snapshot` 출력과 동일 (`schema: "kalman-app-snapshot/1"`). 스키마가 다르면 무시.
- `kalman_paper_state.json` — 독립 모의 엔진이 기록. 스냅샷의 `paper` 필드를 덮어씀:

```json
{
  "updated_utc": "2026-12-14T03:00:05Z",
  "scored_hours": 12,
  "exchange_cash_krw": 1000000,
  "accounts": [{ "rule": "target120", "cash_krw": 994000, "cost_krw": 6006, "realized_krw": 0, "open_orders": 1, "fills": 1 }],
  "open_lots": [{ "rule": "target120", "coin": "SOL", "entry_utc": "2026-12-14T02:00:00Z", "entry_price": 77000, "qty": 0.0779, "cost_krw": 6006, "target_price": 86240, "status": "filled", "reason": "breadth 0.71, age 7h, score 0.981" }],
  "signals": [{ "coin": "SOL", "score": 0.981, "as_of_utc": "2026-12-14T02:00:00Z", "notional_krw": 12000 }]
}
```

## 실행

```bash
cd app
npm install
npm run snapshot   # research/kalman_crypto → data/snapshot.json
npm run dev        # http://localhost:3000
npm test           # 시장 감지 계산 단위 테스트
```

## Vercel 배포

1. Vercel에서 `insk1285/KALMAN` 가져오기 → **Root Directory = `app`**. 리전은 `vercel.json`에서 서울(`icn1`).
2. Drive 연결은 별도 설정이 필요 없습니다 (링크 공유 파일). Drive를 끄려면 `KALMAN_DRIVE=off`.
3. 배포 후 `/api/health`로 시장 데이터·Drive 상태 확인.

## 원칙

- 과거 탐색 결과와 미래 독립 모의 결과를 항상 분리해서 표시.
- 모형 점수는 “7일 목표가 도달” 모형값이며 수익 확률이 아님.
- 자금 배분 수치는 과거 최대 예약 요구액 기준이며 미래 권고가 아님.
- 실거래 연결은 독립 성과·체결 검증과 별도 보안·승인 체계 이전에는 추가하지 않음.
