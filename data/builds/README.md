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
- `coverage.value`는 출처가 명시한 **구성 가능률**(첫 백 build rate 등)만 쓰고 `basis`에 조건(거울/홀드)을 적는다. `coverage.verified:false`는 "출처 서술을 옮겼고 재계산 전". PC 확률은 `output.pc_chance{value,basis,source,verified}`로 분리(같은 수치도 조건이 다르면 상충: 예 Grace System 88.57%(T 홀드, four.lol) vs 26.19%(4줄 클리어 후, 위키)).
- `output.attack_lines`는 출처에 근거가 있을 때만(없으면 null). legacy의 출처 불명 수치는 `legacy` 블록에만 있다.
- `memorization`/`difficulty`/`mirror`는 출처가 말하지 않으면 null(모름). `rating.tier_hint`는 편집값.
- `text.*` 필드는 한국어 자체 요약(원문 복붙 금지), 각 400자 이하.
- `variants[]`는 이름만 있는 경우 `fumen:null`.

## legacy(기존 15개)
- `legacy` 블록(full_name, category, bag, attack, output_lines, requirement, coverage, tier, ref)과 `legacy_ref`가 원문을 보존하고 `training/build_patterns.py`가 이 블록에서 기존 dict를 복원한다(기존 피드백 출력 불변, qa 골든 감시). 텍스트는 수정하지 않는다.
- `legacy.ref_check{status: ok|moved|missing|no_ref, found_at, note, checked}`에 출처 URL 실재 확인 결과와 legacy 서술과의 불일치를 기록했다.
- `BUILD_DATABASE`/`get_all_builds()`는 legacy 15개만 반환한다. 전체는 `training.build_patterns.load_builds_v1()`.

## 수집 방법과 한계
- Hard Drop 위키는 MediaWiki API(`/w/api.php`)의 wikitext를 robots.txt Crawl-delay 10초를 지켜 소수 요청(배치)으로 읽었고, four.lol은 Gatsby `page-data` JSON(MDX 본문)을 읽었다. 둘 다 요약만 저장하고 원문은 저장하지 않는다. TETR.IO 서버에는 요청하지 않았다.
- 접근 차단: avergrove.github.io, sites.google.com, gamertagmythras.com(근거로만 인용된 항목은 unverified).
