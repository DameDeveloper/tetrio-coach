# Build Lab JSON 스키마 (리드 관리 — 변경은 리드에게 요청)

버전: P1 확정판 (모든 파일에 `"schema": "<name>/<n>"`). 필드 추가는 하위호환이면 버전을 올리지 않는다.

## 좌표 규약 (D1 확정)
- 보드: **y=0이 바닥**, x=0이 왼쪽 열. 행 마스크는 `bit x = 열 x`, `rows[0]`이 바닥 행.
- 회전 r: 0=스폰, 1=R(CW), 2=180, 3=L(CCW). 피스: 대문자 `I O T S Z L J`.
- placement의 `(x, y, r)`는 **fumen 피벗 규약**(tetris-fumen과 동일). I/O 피스에서 박스 중심과 다를 수 있으므로 **모든 placement에 `cells`(절대 칸 4개)를 병기**하며, 소비자는 `cells`를 신뢰한다.
- 기존 `training/board_simulator.py` 호환 레이어만 소문자 피스·y-down을 유지하고 내부에서 변환한다.

## placement
```jsonc
{ "piece":"T", "x":4, "y":1, "r":2, "cells":[[x,y],[x,y],[x,y],[x,y]],
  "hold":false,              // 이 피스를 홀드 교환(또는 홀드 저장 후 새 피스)으로 얻었는가
  "spin":"none|mini|full", "lines":2, "attack":4, "b2b":1, "combo":0, "pc":false,
  // 선택 필드
  "t": 1234,                 // 라운드 시작 후 ms (내 플레이 재생 타이밍, 리플레이 전용)
  "frame": 77,               // 리플레이 프레임 (리플레이 전용)
  "heights":[...], "holes":0, "garbage_in":0 }
```

## replay_compare/1  (소유: solver 생성, webui 소비)
```jsonc
{ "schema":"replay_compare/1",
  "source":{"file":"my.ttrm","round":1,"player":"name","seed":123,"queue_source":"bag|seed"},
  "generator":{"tool":"solver","version":"..","weights_version":"..","params":{},"seed":0},
  "queue":["T","I",...],                       // 홀드 전 원본 큐
  "garbage_events":[{"piece_index":12,"lines":3,"hole_x":4}],
  "mine":[<placement>...],
  "bot":[<placement>...],                      // (A) 고스트런
  "rules":{ /* core.Rules 필드(makeRules 형식). 리플레이 옵션에서 읽은 값이면 source에 표시, 없으면 기본값(미검증) */ },
  "bot_policy":{"garbage":"inject_by_piece_index|none"},   // 근사임을 명시
  "bot_info":{"engine":"beam|coldclear","width":60,"lookahead":6,"time_budget_ms":500,"weights_version":".."},
  "eval":{"mine":[{"value":0.0,"features":{}}],"bot":[...]},   // 피스별 "상태 평가값"(누적 아님)
  "bot_hints":[{"index":12,"placement":<placement>,"value_best":0.0,"value_mine":0.0}], // (B) 내 상태 기준
  "divergence":[{"index":12,"gain":3.4,"tags":["hole_created"],"contrib":{},
                 "mine":<placement>,"best":<placement>,"alternatives":[],
                 "board_before":[rows...],"severity":"low|mid|high","note":".."}],
  "summary":{"mine":{},"bot":{}} }
```

## builds/1  (소유: researcher)
- 단일 `data/builds/builds.json`로 시작(2MB 초과 시 `data/builds/fumen/<id>.json` 분리).
- 핵심 필드: `id, names[], name_ko, category(opener|midgame|pc|combo|stacking|defense), phase{bag,stage},`
  `fumen{pages[],verified,source}, variants[], mirror, requires{pieces_any,first_n,hold_needed,note},`
  `coverage{value|null,kind(published|computed|none),basis,source,verified,computed,assumptions},`
  `output{attack_lines|null,kind,sequence,pc,b2b_after}, difficulty(easy|medium|hard|expert),`
  `memorization(1-5,basis), rating{tier_hint,source:"editorial"}, followups[], prereqs[], tags[],`
  `text{summary_ko,strengths_ko,weaknesses_ko,counters_ko}(각 400자 이하 요약), sources[{url,title,accessed,kind,claims[],note}],`
  `status(verified|partial|unverified), legacy_ref`.
- 규칙: 출처 없는 항목 금지(기존 16개 legacy는 예외로 `status:"unverified"`, 텍스트 그대로 이전해 기존 피드백 출력 불변). `coverage.value`가 있으면 `source`와 `basis` 필수. WebFetch로 얻은 fumen은 `verified:false`.

## coverage_report/1, build_path/1, discovered_builds/1  (소유: solver)
solver 설계 보고서 §3.3 형식을 따른다(필드는 solver가 `docs/SCHEMA.md` 변경 요청으로 확정).
- `discovered_builds.json`(solver.discover, 하위호환 추가): 각 `builds[]` 항목에 `family`("tsd"|"tst"|"pc"|"dt", UI 그룹용)와 `generator{id,tool}`(재현용), 최상위에 `dt_probe[]`(`{family:"dt",c,h,tsd_up,stack_key,fumen,coverage:null,output{kind:"DT",sequence},note}`; TSD 두 줄을 TST 스택의 h번째 줄 사이에 끼운 보드에서 TSD->TST가 이어지는 것을 시뮬레이션으로만 확인, 커버리지 없음)와 `generator.families`. id: tsd `disc-<해시>`, tst `disc-tst-<해시>`, pc `disc-pc-<해시>`, dt `disc-dt-<해시>`. `requires.pieces_any[0].pieces`는 같은 피스를 개수만큼 반복(TST/PC는 중복 가능, dt는 `pieces_any:null`).
  - `pc` 항목: 10x4 직사각형을 피스 10개로 채우는 피복 하나(+거울). `coverage.report.method:"exact_dp_pc_tiling"`, 줄 제거를 시뮬레이션하는 순서 DAG(`solver.pc.PCTarget`)로 큐 11개(홀드 1, 완전 정보)에서 정확 계산, `report.cross_check{enumerated,matches_dp,steps:11}`는 가지치기 전수 열거와의 일치, `report.tiling[{piece,cells}]`이 피복의 정확한 분해(fumen은 같은 색 이웃이 모호하므로 이 필드가 기준). `output.pc:true`, `output.kind:"PC"`. 값은 이 한 피복(+거울)만 세는 **하한**이다(다른 피복, 10피스 초과 PC는 세지 않음). 실제 TETR.IO와의 일치는 UNVERIFIED.
  - `dt` 항목: 커버리지 계산 불가(T 2개 + 11피스 이상) -> `coverage.value:null, kind:"none", computed:null, report.method:"unsupported"`. 0이 아니라 null이다.

## practice_session/1  (소유: webui)
```jsonc
{ "schema":"practice_session/1","mode":"replay_queue|build|random","queue":[...],"seed":123,
  "target":{"build_id":"tki-3","fumen":"v115@..","guide_pieces":[<placement>...],"alternatives":[]},
  "handling":{"das":6.5,"arr":0,"sdf":40},
  "result":{"success":true,"time_ms":0,"mistakes":[{"index":4,"expected":<placement>,"actual":<placement>}]} }
```

## recommendation/1  (소유: researcher)
`items[{build_id,rank,score,reasons[{code,text,evidence{field,value,threshold}}],caveats[]}], learning_order[], inputs_used{}, inputs_missing[]` — 근거 문장은 템플릿 + 실제 값 주입으로만 생성한다.

## builds/1 추가 규약 (researcher 라운드 반영)
- 최상위에 `builds[]` 외에 `tier_recommendations`(티어→추천 빌드 id), `candidates[]`(이름만 확인되어 빌드로 승격 전인 항목) 허용.
- `memorization_basis`(예: "editorial") 허용. 기존 15개 legacy 항목은 `legacy` 블록(원문 보존)과 `legacy_ref`를 가진다.
- `coverage.kind="none"`이면 `value`는 반드시 null. `value`가 있으면 `kind`는 published|computed이고 `source`와 `basis`가 필수.
- `training/build_patterns.BUILD_DATABASE`/`get_all_builds()`는 기존 15개만 반환(출력 불변). 신규 포함 전체는 `load_builds_v1()`.

## b2b / combo 규약 (확정)
placement의 `b2b`, `combo`는 **락 직후 값**이며 **-1 = 없음**. `b2b==0`은 B2B 체인 시작(보너스 없음), `>=1`부터 보너스. `combo==0`은 콤보 첫 클리어. core 함수는 락 *이전* 값을 받아 이후 값을 돌려준다(`docs/RULES.md`).

## builds/1 추가 규약 2 (P2 researcher 반영)
- `status` 의미: **verified** = 출처 본문을 읽고 요약했고 fumen을 출처 페이지에서 직접 수집해 `core.fumen.decode`로 디코드·왕복이 성공함. **빌드의 정답성이나 커버리지를 독립 재계산했다는 뜻이 아님**(UI·추천에서 "출처 확인됨" 수준으로만 표현). **partial** = 본문 요약은 했으나 fumen/수치 일부 미확인. **unverified** = 스니펫/출처 불명(legacy 15개 포함).
- `coverage.value`는 출처에 적힌 값을 옮긴 것이며 `verified:false`는 "solver 재계산 전"을 뜻한다. 재계산되면 `coverage.computed`(+`assumptions`)에 별도 기록.
- `requires.pieces_any`: `[{pieces:[...], order?:[a,b]}]`, 하나라도 만족하면 통과하는 사전 필터. `order`는 큐 등장 순서(홀드 때문에 배치 순서와 다를 수 있음). `null` = 미상, `first_n:null` = 첫 bag 7개. `mirror_ok:true`이면 거울(S↔Z, L↔J) 합집합.
- `output.pc_chance{value,basis,source,verified}`: PC 확률은 커버리지와 별도 필드. `fumen.note`, `fumen.page_count`, `legacy.ref_check{status,found_at,note,checked}` 허용.

## garbage_events 규약 (확정, 정본 = core.replay)
`garbage_events[i].piece_index = k`는 **0-based k번째 락 직후** 가비지가 올라온다는 뜻이다. 즉 소비자는 배치 k를 적용한 **뒤**, 배치 k+1을 적용하기 **전에** `lines`줄·`hole_x` 열로 가비지를 올린다. `placements[k].garbage_in`/`heights`/`holes`는 이 가비지가 반영된 값이다. 소비자(webui, solver, qa 검증기) 전원이 이 규약을 따른다.

## replay_compare/1 추가 필드 (solver P2 반영, 하위호환)
`source.queue_check`(match|offset|mismatch|unverified|no_events), `source.queue_trust`(high=match/offset, low), `rules_source`(replay_options|default_fallback), `warnings[]`, `bot_hints[].best_is_mine`, `bot_hints[].alternatives[]`, `bot_info.{nodes,cache_hits,cache_misses,truncated,elapsed_ms,profile}`. 출력 placement에서 `rows_after`/`next`/`hold_piece`는 제거됨. `round_idx`는 `extract_rounds` 결과 목록의 0-based 인덱스.

## practice_session/1 확장 필드 (webui P3 반영)
`placements[]`, `result.pieces`, `result.pps`, `result.attack` 허용.

## builds/1 추가 규약 3 (P3 researcher 반영)
- `execution{soft_drop,...}`, `audience{level:beginner|advanced|null,...}`, `warnings[{code,text_ko,source}]`(예: `misc_not_for_beginners` = four.lol의 "기타 분류, 초보자는 다른 셋업 먼저" 경고 요약), `conflicts[]`(출처 간 상충은 값을 고르지 않고 모든 주장을 출처와 병기), `output.attack_basis`(예: DT Cannon 11줄=빈 필드 기준, 12줄=B2B 유지 상태 가정)를 허용한다. 모두 출처 서술에서만 채운다.
- 추천(`recommendation/1`)은 `tags`, `rating.tier_hint`, `tier_recommendations`(편집값)를 점수에 쓰지 않는다. 값이 null인 성분은 제외 후 가중치를 재정규화하고 caveat에 적는다. item에 `data_coverage`(채워진 가중치 비율)와 `warnings`(출처 경고 인용)를 포함한다.

## replay_compare/1 추가 필드 (webui 3a, 하위호환)
- `bot_level{attack_per_piece,tier,tier_attack_per_piece,basis,verified}`: 비교 봇의 수준. 수치는 `solver/weights.json`의 `bot_level.attack_per_piece`(단일 출처, 재보정 시 여기만 갱신), `tier`는 `training/models/tier_benchmarks_all.json`의 티어별 APM/(PPS*60)에서 가장 가까운 티어(생성 시 계산). 합성 데이터 기준이라 `verified:false`. 없을 수 있음.
- **난이도 레벨 연결(compare p2-1, 추가 필드만)**: `build_replay_compare(level=...)`가 `'auto'`/`'L1'..'L6'`이면 고스트런을 `solver/levels.py` 레벨로 돌리고(힌트/분기점은 그대로 `profile`) `bot_level`에 `level`(예 `"L3"`), `mistake_rate`(피스당 무작위 합법 수 확률), `level_source`(`"auto"`=내 라운드 APP로 선택, `"manual"`=지정)가 더해진다. 이때 `attack_per_piece`는 `levels.MEASURED`의 그 레벨 합성 150피스 측정값, `basis="levels/1 합성 150피스 측정"`, `tier`/`tier_attack_per_piece`는 위와 같은 최근접 티어 계산, `verified:false`(실제 TETR.IO와 등가는 UNVERIFIED). `bot_info`에는 `level`, `mistake_rate`, `level_source`, `ghost_profile`(고스트런 프로파일), `user_attack_per_piece`(내 라운드 총 공격/피스)가 더해진다(`bot_info.profile`/`width`/`depth`는 힌트용 프로파일 값 그대로). `auto`는 내 피스가 20 미만이면 `L4`, 아니면 `levels.level_for_attack_per_piece(내 APP)`. `level` 없음(None)이면 이전과 비트 단위로 같은 출력(`bot_level`은 weights.json 값). 서버: `POST /api/analyze` 본문 `level`(`auto`|`L1`..`L6`, 생략=`auto`, 그 외 400 `bad level`), 캐시 키에 level 포함.
- `user_ahead[]`: 같은 피스 인덱스에서 `eval.mine[i].value >= eval.bot[i].value`인 인덱스. 이 구간은 개선 제안을 하지 않는다. 없으면 소비자가 `eval`에서 직접 계산한다.
- `divergence[]`(분기점)는 이전과 같이 봇 최선수 평가가 내 수보다 `min_gain` 이상 높은 곳만 담는다(사용자가 봇 이상인 곳은 분기점이 아니다).

## builds/1 `completeness` (파생값, 저장하지 않음)
UI/로더가 계산한다. `fumen.pages` 비어있지 않음(F), `difficulty != null`(D), `output.attack_lines != null` 또는 `output.sequence` 비어있지 않음(O) 세 조건 중: 3개 충족 = `"full"`, 1~2개 = `"partial"`, 0개 = `"empty"`. 현재 68개 중 full 10 / partial 53 / empty 5(2026-12-01). `coverage.computed`가 null이어도 completeness와 무관하다(computed는 솔버 지원 여부).
- 2026-12-01 재검증 메모: legacy 블록 항목의 status 상한은 **partial**이다. legacy 항목이 `verified`가 되려면 `fumen.verified=true` + 비-legacy 출처 중 `claims`에 `"fumen"`이 있는 교차확인 출처가 필요하다(validate.py). 현재 dt-cannon만 verified(출처 페이지 fumen과 완전 일치). tki/pco/hachispin/mko/stsd는 four.lol 첫 bag 완성 모양이 이미지뿐이라 일치 근거가 없어 `fumen.verified:false`, status=partial, `coverage.computed`는 유지하되 현재 fumen 기준 참고값(모양 미확인). 후보와 공개 수치 대조는 `docs/FUMEN_CANDIDATES.md`. 사유는 `sources[]` note에 기록하고 `warnings`에는 넣지 않는다(추천 caveat로 노출됨). UI는 `fumen.verified === false`를 "모양 미확인" 경고 키로 읽는다.
