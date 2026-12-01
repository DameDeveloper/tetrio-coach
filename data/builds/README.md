# data/builds — 빌드 DB (builds/1)

- `builds.json`: `{schema, builds[], tier_recommendations{}, candidates[]}`. 필드 정의는 `docs/SCHEMA.md`(builds/1)를 따르고 아래는 추가 규약.
- 검증: `python data/builds/validate.py` / 테스트: `python -m pytest data/builds recommender/tests -q`
- **legacy 항목**(기존 15개): `legacy` 블록(full_name, category, bag, attack, output_lines, requirement, coverage, tier, ref)과 `legacy_ref`(기존 name)로 원문을 보존한다. `training/build_patterns.py`가 이 블록에서 기존 dict를 그대로 복원하므로 기존 피드백 출력은 불변이다. 출처 불명 커버리지 수치는 `coverage.value`에 넣지 않고(null) `legacy.coverage` 문자열로만 둔다.
- 신규 항목은 `legacy` 블록이 없고, 출처 URL이 1개 이상 있어야 한다(`kind:"legacy"`는 출처로 치지 않음). 모든 신규 항목은 현재 `status:"unverified"`(검색 스니펫만 확인, 본문·fumen 미확인).
- 모르는 값은 null(difficulty, memorization, requires.*, output.*)이며 추천 엔진은 null을 "정보 없음"으로 취급하고 caveat을 붙인다.
- `memorization`은 1~5 정수와 `memorization_basis`(예: "editorial")를 함께 둔다.
- `rating.tier_hint`는 편집값(권장 시작 티어 하한). `tier_recommendations`는 legacy 이름 기준의 기존 티어별 목록.
- `candidates[]`: 이름만 확인됐고 출처 URL/내용이 없는 후보(`candidate`) 또는 출처를 못 찾은 이름(`no-source`). 빌드로 승격하려면 출처 확인 필요.
- 승격 절차(허용 후): 페이지 본문을 요약(복붙 금지, 필드당 400자 이하)하고 fumen은 curl로 수집·디코드 검증 후 `fumen.verified:true`, `status`를 `partial|verified`로 올린다.
