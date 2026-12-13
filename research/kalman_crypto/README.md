# KALMAN Crypto — 급락 후 반등 연구

기존 ETF 연구와 독립된 공개 시장 데이터 기반 연구이다. 실제 거래소 주문, 인증 정보, 실제 계좌 및 운영 배포는 범위에 포함하지 않는다.

## 연구 인계

- [핵심 결과와 의사결정](docs/HANDOFF.md)
- [연구 진행 및 다음 과제](docs/TASK_REGISTRY.md)
- [데이터 목록 및 SHA-256](docs/data_manifest.csv)
- [원본/이식 코드 해시](docs/source_manifest.json)
- [검증 결과 목록](docs/evidence_manifest.json)
- [요약 지표 JSON](docs/summary.json)

## 재현 방법

Python 3.12 권장. 원래 검증 환경 Windows, NumPy 2.5.4, requests 2.34.2. 원시 거래소 데이터는 커밋하지 않는다. 데이터 목록은 서로 중복되는 구간을 포함한다.

    python -m pip install -r research/kalman_crypto/requirements.txt
    python research/kalman_crypto/prepare_workspace.py
    python research/kalman_crypto/smoke_test.py --workdir research/kalman_crypto/.work
    python research/kalman_crypto/verify_evidence.py

실제 과거기간 재현은 새 작업 폴더에 공개 시간봉/분봉 데이터 원본을 준비하고 해시 일치를 확인한다.

    python research/kalman_crypto/prepare_workspace.py --workdir research/kalman_crypto/.work-replay --data-dir /path/to/verified-candles --require-all-data
    cd research/kalman_crypto/.work-replay
    python grid_g131.py core
    python grid_g131.py additional
    python grid_g131.py minute
    python grid_g131.py omit

원본 파일은 TH PC 연구 디렉터리에 보존한다. 공개 데이터 다운로드용 레거시 스크립트가 있으나 시점이나 상장 상태가 달라지면 해시가 달라질 수 있다. 동일 데이터 확보가 불가능하면 동일 결과 재현이라고 주장하지 않는다.

| 코드 범위 | 역할 |
|---|---|
| grid_recovery, grid_pool, grid_order_v2/v4 | 원가·재고·주문 모델·공통 데이터 처리 |
| grid_adaptive_v2, grid_crash_context, grid_crash_phase | 적응형 주문량·시장 맥락·급락 사건 |
| grid_g96, grid_g101, grid_g107 | 시간 청산·부분 청산·위험 제한 |
| grid_g113, grid_g119, grid_g125, grid_g131 | 익절 목표·추적 익절·보유시간 대조군 |
| grid_paper, grid_g112, grid_g130_paper, grid_g136_paper | 오프라인 모의 계좌 및 체크포인트 |
| grid_g105_g106, grid_g111_ws, grid_g118_shadow | 제한된 공개 시세/호가 진단 (실제 주문 없음) |
| 기타 scripts | 이전 연구 버전, 다운로드, 보고 및 코드 생성 보존본 |

레거시 생성/패치 스크립트는 읽기용 이력이며 일괄 실행하지 않는다. 초기 모형의 알려진 한계(같은 캔들 체결 순서, 학습 레이블 경계, 중복 평가)는 최신 결과와 혼동하지 않는다. 소스 경로만 이식했다. CI는 합성 테스트와 보관 증거의 무결성 검증이며 원시 데이터 기반 전체 백테스트가 아니다. 상시 모의 운용과 독립 미래 검증은 미완료이다.

## 최신 G137–G142

- [고정 비교군과 독립 미래 검증](docs/G137_G142.md)
- [사전 등록 프로토콜](models/grid_g137_protocol.json)

## G143–G146

- [Recovery, timeout, capital sensitivity](docs/G143_G146.md)
- Use grid_g144_recovery.py --capture for manual frozen capture; do not run the unlocked legacy capture concurrently.

## G147–G150

- [Gap, visible-depth and funding diagnostics](docs/G147_G150.md)

## G151–G154

- [Reservation counterfactual and funding risk](docs/G151_G154.md)
- Use grid_g153_buffer.py only in a separate retrospective workspace. The G137.1 prospective engine is unchanged.
