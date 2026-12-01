# data/builds — 빌드 DB (builds/1)

- `builds.json`: `{schema, generated, builds[], tier_recommendations{}, candidates[]}`. 기본 필드는 `docs/SCHEMA.md`(builds/1), 아래는 추가 규약. **builds.json이 단일 진실 원본**(생성 스크립트 없음, 직접 수정 후 검증).
- 검증: `python data/builds/validate.py` / 테스트: `python -m pytest data/builds recommender/tests tests/py/test_builds_schema.py -q`

## status 정의
- `verified`: 출처 페이지 본문을 읽고 직접 요약했고(sources[].claims에 근거 필드 표시), 같은 출처 페이지에서 받은 fumen이 `core.fumen.decode`로 디코드되며 decode→encode→decode가 동치(`fumen.verified:true`).
- `partial`: 본문을 읽고 요약했으나 검증된 fumen이 없다.
- `unverified`: 본문 미확인이거나 출처 불명(기존 legacy 15개 포함, 차단 도메인 avergrove/sites.google/gamertagmythras에만 근거한 항목).
- `fumen.verified:true`는 "출처 페이지에서 직접 수집 + 디코드 성공"이지 "정답 빌드임을 독립 검증"이 아니다. `fumen.pages[0]`은 출처 페이지의 첫(또는 `fumen.note`에 적은 절의 첫) fumen이며, 여러 fumen이 있는 페이지의 나머지는 담지 않았다. 위키 출처 fumen은 풀 연습 시퀀스(수십 페이지)라 시작 단계 여부가 미확정이다.

## 필드 규약
- `requires.pieces_any`: 대안 배열 `[{"pieces":["J","S"],"order":[["J","S"]]}]`. 하나라도 만족하면 빌드 가능(사전 필터). 대안 = pieces의 모든 종류가 (홀드 허용 시) 큐 앞 `first_n`개 안에 있고, `order`의 `[a,b]`는 **큐 등장 순서**상 a가 b보다 먼저(홀드 때문에 실제 배치 순서는 다를 수 있음). `first_n:null`은 "출처가 early라고만 서술"(= 첫 백 7개로 취급 + caveat). `pieces_any:null`은 조건 미상(없음이 아님): solver가 fumen 기반으로 계산. `mirror_ok:true`면 커버리지에 거울(S↔Z, L↔J) 합집합을 쓴다. 출처가 명시한 조건만 채웠고 solver의 `coverage.computed`가 정답이다.
- `coverage.value`는 출처가 명시한 **구성 가능률**(첫 백 build rate 등)만 쓰고 `basis`에 조건(거울/홀드)을 적는다. `coverage.verified:false`는 "출처 서술을 옮겼고 재계산 전". PC 확률은 `output.pc_chance{value,basis,source,verified}`로 분리(조건이 다른 수치를 섞지 않는다. 예: Hard Drop의 26.19%(220/840, 4줄 클리어 후)는 PC Setups 페이지의 Mountainous Stacking 2/Gamushiro/Rainfall 절 수치이며 Grace System의 88.57%와 무관).
- `output.attack_lines`는 출처에 근거가 있을 때만(없으면 null). legacy의 출처 불명 수치는 `legacy` 블록에만 있다.
- `memorization`/`difficulty`/`mirror`는 출처가 말하지 않으면 null(모름). `rating.tier_hint`는 편집값.
- `text.*` 필드는 한국어 자체 요약(원문 복붙 금지), 각 400자 이하.
- `variants[]`는 이름만 있는 경우 `fumen:null`.

## 출처가 서술한 속성(추천 엔진이 쓰는 필드)
- `execution{soft_drop:true|false|null, note, source}`: 출처가 소프트드롭 필요 여부를 서술한 경우만(현재 6개). 속도/피니스 약점 매칭에만 쓴다.
- `audience{level:"beginner"|"advanced"|null, note, source}`: 출처가 대상 수준을 서술한 경우만(현재 5개).
- `conflicts[{field, claims[{value,basis,source}], note}]`: 출처 간 상충은 값을 하나로 고르지 않고 병기한다(현재: Gamushiro 제작자, C-Spin/TKI 이름 혼용). 조건이 다른 값은 상충이 아니라 `basis`로 구분한다(예: DT Cannon 11줄=빈 필드에서 시작, 12줄=선행 B2B 유지 상태).
- `warnings[{code,text_ko,source}]`: 출처가 명시한 경고(현재 `misc_not_for_beginners` 6개: four.lol이 sailboat, black-tea-cannon, viper, sd-pc, tt-pc, sakanas-tsd-pc를 "기타" 분류로 표시하고 초보자에게 다른 셋업을 먼저 배우라고 경고한다. 문구는 four.lol 사이트 컴포넌트의 경고 메시지를 요약). 해당 source는 `claims:["warnings"]`로 표시한다. 추천 엔진은 초보 티어(C/B/B+)에서 점수에 0.6을 곱하고 모든 사용자에게 caveat로 인용한다. sd-pc/tt-pc는 같은 페이지에서 제작자의 초보자 권장과 이 경고가 엇갈려 `audience.level=null` + `conflicts`로 병기했다.
- `tags`, `rating.tier_hint`, `tier_recommendations`는 **편집값**이라 UI 필터용일 뿐 추천 점수에 쓰이지 않는다(`recommender/tests`가 검증).

## 추천 엔진 규칙 요약 (`recommender/recommend.py`, `recommender/weights.json`)
- 약점 보완 = 약점 category별 hit(0~1)의 가중 평균. speed/finesse는 `execution.soft_drop`, attack/tspin/build는 `output.sequence`의 공격 이벤트 수(상한 2), defense는 `category`. 근거가 없으면(null) 그 성분을 빼고 가중치를 재정규화한다.
- 그 외 성분: 큐 커버리지(solver 제공), 선호(`derive_attrs` 속성과 일치), 목표(apm/vs/pc/consistency: pc는 `output.pc_chance`, consistency는 `coverage.value`), 대상 수준(`audience`).
- 성분이 비어 있는 빌드는 `data_coverage`(채워진 가중치 비율)만큼 점수를 감쇠(하한 0.5)하고 status 계수(verified 1.0, partial 0.95, unverified 0.85)를 곱한다. 비어 있는 성분과 상충 항목은 caveat에 적는다.

## coverage_report/1 → `coverage.computed` 승격 절차 (solver 라운드 후 연동, 현재는 문서만)
1. solver가 `coverage_report/1`(빌드별 `build_id, value(0~1), n_queues, assumptions{hold,mirror,slack,preview...}`)을 만든다. 필드가 다르면 solver가 `docs/SCHEMA.md`에 확정하고 이 절차를 맞춘다.
2. 연동 스크립트(`data/builds/`에 stdlib로 추가 예정)는 각 `build_id`의 `coverage.computed = {value, n_queues, assumptions, tool, generated}`만 쓰고 `coverage.value/source/basis`(출처 수치)는 건드리지 않는다. 출처 수치와 computed가 모두 있으면 `abs(diff) > 0.02`인 항목을 불일치 목록으로 보고하고 자동 덮어쓰기는 하지 않는다.
3. `kind`는 출처 수치가 있으면 `published`를 유지하고 computed만 별도 필드로 둔다. 출처 수치가 없던 빌드는 `kind:"computed"`, `value=computed.value`, `source="solver coverage_report"`, `basis=assumptions 요약`으로 올리고 `verified:false`로 둔다(독립 재현 전).
4. 승격 후 `python data/builds/validate.py`와 `tests/py/test_builds_schema.py`를 통과해야 한다. requires 사전 필터와 computed가 어긋나면(필터 통과 0인데 computed>0 등) 보고한다.

## legacy(기존 15개)
- `legacy` 블록(full_name, category, bag, attack, output_lines, requirement, coverage, tier, ref)과 `legacy_ref`가 원문을 보존하고 `training/build_patterns.py`가 이 블록에서 기존 dict를 복원한다(기존 피드백 출력 불변, qa 골든 감시). 텍스트는 수정하지 않는다.
- `legacy.ref_check{status: ok|moved|missing|no_ref, found_at, note, checked}`에 출처 URL 실재 확인 결과와 legacy 서술과의 불일치를 기록했다.
- `BUILD_DATABASE`/`get_all_builds()`는 legacy 15개만 반환한다. 전체는 `training.build_patterns.load_builds_v1()`.

## 수집 방법과 한계
- Hard Drop 위키는 MediaWiki API(`/w/api.php`)의 wikitext를 robots.txt Crawl-delay 10초를 지켜 소수 요청(배치)으로 읽었고, four.lol은 Gatsby `page-data` JSON(MDX 본문)을 읽었다. 둘 다 요약만 저장하고 원문은 저장하지 않는다. TETR.IO 서버에는 요청하지 않았다.
- tetris.wiki는 MediaWiki API(`/api.php`)로 4개 문서를 1회 요청해 본문을 확인했다(DT Cannon, STSD setups, Imperial Cross setups, TETR.IO). robots.txt에 Crawl-delay 없음, 요약만 저장.
- fumen 선택: four.lol 페이지의 첫 fumen이 '완성된 피스가 칠해진 형태(색 칸 4의 배수)'가 아니면 같은 페이지에서 그 조건을 만족하는 첫 fumen으로 바꿨고 `fumen.note`에 번호를 적었다(연습 화면에서 목표 모양으로 쓰기 위함).
- 접근 차단: avergrove.github.io, sites.google.com, gamertagmythras.com(근거로만 인용된 항목은 unverified).
