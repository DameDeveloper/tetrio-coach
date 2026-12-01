# 봇 탐색 가속 제안 (Build Lab, 항목 3c)

작성: 조사 전용(코드 변경 없음). 표기: **[측정]** 이 환경에서 직접 잰 값, **[추정]** 근거 있는 추정, **UNVERIFIED** 확인 못 한 주장.

## 0. 현재 상태 (측정)
- `solver/beam.py`: 루트 공정 빔서치, 노드 수 상한(`max_nodes`)으로 결정적, `time_ms`는 안전장치. 프로파일 fast(폭16/노드4500)·default(폭60/16000)·deep(폭200/60000).
- 이동 생성은 이미 비트 행(`solver/bits.py`) tier1 + 필요할 때만 `core.reachable`(tier2, 1.1~1.8ms/호출, README 수치). 캐시 `(rows,piece,tier2)` 있음.
- 짧은 프로파일 **[측정]** (Python 3.12, 합성 7-bag 큐, 빈 보드 시작 8수, fast): 36,984 노드 / 0.55 s = 약 67k 노드/s (cProfile 켜면 1.5 s). 캐시 적중 448 / 미스 1067.
  cProfile tottime 비중: `evaluate.features` 28%(누적 52%), `evaluate.value` 8%(누적 13%), `evaluate.heights` 7%, `evaluate_lock` 4%, `beam.search` 자체 4.5%. 이동 생성은 tier1 보드에서는 상위 10에도 없음.
- 주의: 이 측정은 낮은 보드 + tier1 위주다. 실제 리플레이(가비지, 높은 스택)에서는 tier2 비중이 커진다(README: compare 100수 28 s, 캐시 적중 33%). 실제 .ttrm 프로파일은 미실시 **[한계]**.
- 결론: 핫패스는 이동 생성이 아니라 **노드당 평가(features/value)** 다. 빔 폭·깊이를 키우면 노드가 선형으로 늘고 그 비용이 그대로 곱해진다.

## 1. 옵션 비교

### (1) 빔서치+평가를 JS WebWorker로 포팅
- 현황: `webapp/js/engine/movegen.js`에 `reachable`/`findPath`, spin/attack/board 패리티는 있음. **평가(`evaluate.py`), `bits`(tier1), 빔서치, 큐 처리는 JS에 없음**(engine 디렉터리 확인). 즉 "패리티 보유"는 이동 생성·규칙까지만이고 봇 본체는 새로 포팅해야 한다.
- 속도: V8 JIT에서 정수 비트 연산 위주 코드는 CPython 대비 보통 10~50배 **[추정]**. 서버 왕복 없음, 사용자 코어 병렬(Worker N개) 가능.
- 노력: 5~8일 (evaluate 포팅 + 빔서치 + Python/JS 결과 동일성 검증 하네스 + 가중치 JSON 공유).
- 위험: 두 구현의 **결정성 드리프트**(tie-break 정렬, 부동소수점 합산 순서 -> 같은 노드 수여도 다른 수). Python은 `compare` 결과 계약의 원본이므로 불일치 시 어느 쪽이 정답인지 정책 필요. 유지보수 2중화.
- 라이선스: 없음(자체 코드). PyInstaller 영향: 없음(정적 파일). 결정성: 노드 상한 방식 그대로 이식 가능하나 골든 벡터 테스트 필수.

### (2) Cold Clear 실통합
- 라이선스: **MPLv2** (https://github.com/MinusKelvin/cold-clear 확인, MIT/Apache 아님). 파일 단위 카피레프트: Cold Clear 소스를 수정해 배포하면 그 파일은 공개해야 하고, 수정 없이 바이너리로 링크/동봉하는 것은 가능하나 고지문 필요. 저장소의 `NOTICES`/배포 정책과 맞는지 확인 필요.
- 상태: 저장소 **2024-01-22 아카이브**(읽기 전용). 업스트림 수정 불가, ABI는 사실상 동결(안정적이긴 하나 버그 수정 없음).
- 바이너리: 릴리스 미러 기준 Build 1에 Windows DLL이 있었으나 "깨졌을 수 있음" 표기, Build 7은 Windows 바이너리는 있으나 **DLL 없음**(C API 미갱신) (https://github.imc.re/MinusKelvin/cold-clear/releases). 따라서 DLL은 `cargo build --release -p c-api`로 **직접 빌드**해야 한다(README 확인). 빌드 재현성·CI 부담.
- WASM: README에 WASM 빌드 언급 없음, 웹 데모 링크만 있음. 공식 WASM 빌드는 **UNVERIFIED(없는 것으로 보임)**. 브라우저 내 사용은 직접 wasm 타깃 컴파일(스레드/시간 의존 코드 수정 필요) -> 노력 큼.
- 속도/강도: 단연 최강(실전 봇), 단 이득의 일부는 우리 평가함수가 아니라 Cold Clear의 것이라 "우리 가중치 기반 코칭(항목별 기여도 설명)"과 설명 가능성이 단절됨. `divergence.py`의 항목 분해가 불가능.
- 결정성: Cold Clear는 멀티스레드·시간/노드 기반이며 `min_nodes/max_nodes` 옵션이 있으나 스레드 1개 + 고정 시드로도 재현성은 **UNVERIFIED**. 저장소 요구(노드 상한 결정성)와 충돌 위험.
- `training/cold_clear_engine.py`: ctypes 어댑터는 실 라이브러리로 **한 번도 실행 못 함**(파일 docstring/README 107행), 구조체 배치·홀드 초기화는 가정. 어댑터는 출발점일 뿐.
- 노력: 어댑터 검증+DLL 빌드+PyInstaller 동봉+라이선스 고지+결정성 조사 = 7~12일. PyInstaller: `--add-binary`로 DLL 동봉은 가능(경로는 `sys._MEIPASS`), MSVC 런타임 의존 확인 필요(Rust 기본 MSVC 툴체인이면 vcruntime 필요) **[추정]**.

### (3) 더 저렴한 Python 개선
각각 노드/s 개선은 **[추정]**, 위 프로파일 비중 기준.
| 안 | 내용 | 기대 | 노력 | 결정성 |
|---|---|---|---|---|
| 3a | `features`를 한 번의 행 순회로 합치기(heights, holes, bumpiness, tslot을 한 루프, 컬럼 높이 증분 갱신), `value`의 dict 순회를 고정 튜플 곱합으로 | 평가 1.5~2.5배 -> 전체 1.3~1.8배 | 1~2일 | 동일(수치 동일하도록 회귀 테스트로 고정) |
| 3b | 평가 결과 캐시 `(rows,hold,next5,b2b)` -> value. 빔 중복 상태가 많을 때 유효 | 적중률에 의존, 10~30% | 0.5일 | 동일 |
| 3c | 루트 이동별 `multiprocessing`(ProcessPool, 루트 후보를 청크로) | 코어 수에 가까운 배수(4코어 3x 이하), 단 프로세스 기동·피클 비용, 빔은 루트 공정이라 합치기 필요 | 2~3일 | 청크별 노드 상한을 고정 분배하면 결정적, 단 단일 전역 `max_nodes`와 의미가 달라져 결과 변경 |
| 3d | numpy 벡터화 | 노드당 작은 정수 연산이라 배열 오버헤드가 이득을 상쇄할 가능성 큼 | 3일+ | 비권장 |
| 3e | Cython/mypyc로 `bits`+`evaluate` 컴파일 | 3~10배 **[추정]** | 3~5일 | 동일. 단 PyInstaller/CI에 C 컴파일러 필요, 휠 배포 부담 |

### (4) 알고리즘 측면 (코드 변경 작음, 구현이 가장 쌈)
- **반복 심화 + 노드 예산**: 깊이 d를 1부터 올리며 노드 예산 소진 시 직전 깊이 결과 채택. 결정성 유지(예산이 노드 수). 좋은 수를 일찍 확보해 default 폭을 줄일 수 있음. 1~2일.
- **적응 폭/가지치기**: 평가 후 상위 K 외에 "최고값 대비 마진 밖" 노드 제거, 쿼이센스 이동(라인 안 지우고 구멍 만드는 수) 후보 제한. 노드 30~50% 절감 가능하나 강도 손실은 측정 필요 **[추정]**. 1~2일.
- **루트 값 재사용(트리 재사용)**: 고스트런에서 다음 수 탐색에 직전 빔의 후속 노드 재사용. 구현 복잡, 결정성 유지 가능. 3~4일, 이득 20~40% **[추정]**.
- 가장 큰 구조적 이득은 노드 수 자체 감소(가지치기)이며 언어/플랫폼 이득과 곱해진다.

## 2. 순위 추천
1. **3a + 3b + (4) 반복 심화·가지치기** : 총 약 3~5일, 합산 약 2~3배 **[추정]**, 위험 최소, 결정성·번들 영향 없음, 가중치/설명 가능성 유지. `fast` 프로파일을 같은 시간에 폭·깊이 확대로 환원.
2. **(1) JS WebWorker 포팅** : 10배대 이득이 필요하고 Build Lab이 브라우저에서 사용자 CPU를 쓰는 방향이면 채택. Python은 정답 원본으로 두고 골든 벡터로 패리티 고정. 5~8일.
3. **3e Cython** (서버/PyInstaller 경로에서 계속 Python이 필요할 때) 또는 **3c 멀티프로세스**.
4. **(2) Cold Clear** : 강도 천장은 가장 높으나 MPLv2, 아카이브, DLL 직접 빌드, 결정성 미검증, 설명 가능성 상실로 코칭 제품에는 부적합. 별도 "강한 상대 봇" 선택 기능으로만 후순위 검토.

## 3. 최소 첫 단계 (0.5~1일)
1. 실제 `.ttrm` 한 라운드로 `python -m solver compare ... --profile fast`를 cProfile 해서 tier2 비중을 확인(본 문서 측정은 합성 tier1 위주).
2. `evaluate.features`/`value` 속도 개선(3a)을 `tests/py` 기존 평가 회귀 테스트로 수치 동일성 확인하며 적용 -> 노드/s 재측정. 동일 `max_nodes`에서 출력 JSON이 바이트 단위로 같아야 함.
3. 효과가 기대 이하이면 (1) 포팅 결정 회의, 아니면 (4) 반복 심화로 진행.

## 4. 미확인/한계
- 합성 큐·빈 보드 8수의 측정이며 실제 리플레이 부하 미측정. 다른 에이전트의 테스트 실행으로 타이밍 잡음 가능.
- JS/WASM/Cold Clear 속도 배수는 모두 **추정**. Cold Clear 재현성·MSVC 의존·WASM 부재는 UNVERIFIED.
- 출처: https://github.com/MinusKelvin/cold-clear , https://github.imc.re/MinusKelvin/cold-clear/releases
