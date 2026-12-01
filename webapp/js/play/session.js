// 연습 세션: practice_session/1. 모드 replay_queue | build | random. 게임(handling.js) + 목표 가이드 + 되돌리기 + 힌트 + 결과.
//
// 목표(가이드) 두 종류:
//  - 순서 있음(fumen op 시퀀스, replay 분기점의 best): guideStates()로 k번째 가이드 후 보드(rows)를 만들고, 현재 보드가 어떤 상태의
//    부분집합이면 경로 위(deviates.js). 라인 클리어는 가이드 상태에 반영되어 있다.
//  - 순서 무관(도해형 fumen, o.unordered): 라인 클리어로 행이 내려가도 일관되도록 '행 id' 좌표계로 환산해 비교한다.
//    ids[y] = 현재 y 행에 해당하는 도해 행 번호. 놓은 칸을 (x, id)로 기록하고 목표 칸 집합 F 의 부분집합이면 경로 위.
import * as G from '../lib/gamefacade.js';
import { PlayGame } from './handling.js';
import { deviates, exactIndex, isComplete, cellCount } from './deviates.js';
import { W, H } from '../render/theme.js';

const placementOf = (rec) => ({ piece: rec.piece, x: rec.x, y: rec.y, r: rec.r, cells: rec.cells, hold: rec.hold, spin: rec.spin, lines: rec.lines,
  attack: rec.attack, b2b: rec.b2b, combo: rec.combo, pc: rec.pc, t: rec.t, frame: rec.frame });
const guideOut = (g) => ({ piece: g.piece, x: g.x, y: g.y, r: g.r, cells: g.cells, spin: g.spin || 'none' });
const round2 = (v) => Math.round(v * 100) / 100;
const identityIds = () => Array.from({ length: H }, (_, i) => i);

// o: {mode, queue, seed, qi, rows, garb, grid(Uint8Array, 시작 색 격자), hold, unordered, target:{build_id, fumen, guide_pieces, alternatives},
//     handling:{das,arr,sdf (프레임)}, lockTime(프레임), rules, gravity, onFinish(json)}
export function createSession(o) {
  const rules = o.rules || G.makeRules();
  const target = o.target || null;
  const guideSets = [];
  if (target) {
    if ((target.guide_pieces || []).length) guideSets.push(target.guide_pieces);
    for (const a of target.alternatives || []) { const g = Array.isArray(a) ? a : a && a.guide_pieces; if (g && g.length) guideSets.push(g); }
  }
  const startRows = (o.rows || []).slice(), startGarb = o.garb ? o.garb.slice() : startRows.map(() => 0);
  const unordered = !!o.unordered && guideSets.length > 0;
  const states = unordered ? [] : guideSets.map((g) => G.guideStates(startRows, startGarb, g, rules));
  // 라인 클리어가 없으면(칸 수가 4씩 증가) 남은 가이드 전체를 고스트로 그려도 좌표가 어긋나지 않는다
  const clean = states.map((st) => st.every((s, i) => cellCount(s) === cellCount(st[0]) + 4 * i));
  const trackDeviation = o.mode === 'build' && guideSets.length > 0;
  const F = new Set(unordered ? guideSets[0].flatMap((g) => g.cells.map(([x, y]) => x + ',' + y)) : []);
  const key = (x, id) => x + ',' + id;

  const S = { game: null, grid: null, state: 'playing', reason: '', frames: 0, attack: 0, lines: 0, placements: [], mistakes: [], undoCount: 0,
    deviating: false, hint: null, stack: [], finishedCb: false, result: null, ids: identityIds(), placed: new Set() };

  function init() {
    S.grid = o.grid ? o.grid.slice() : new Uint8Array(W * H);
    S.state = 'playing'; S.reason = ''; S.frames = 0; S.attack = 0; S.lines = 0; S.placements = []; S.mistakes = []; S.undoCount = 0;
    S.deviating = false; S.hint = null; S.result = null; S.finishedCb = false; S.ids = identityIds(); S.placed = new Set();
    S.game = new PlayGame({ queue: o.queue, qi: o.qi || 0, rows: startRows, garb: startGarb, hold: o.hold || null, handling: o.handling, rules,
      gravity: o.gravity, lockTime: o.lockTime, onLock });
    S.stack = [snap(S.game.initial)];
  }
  const snap = (gs) => ({ game: gs, grid: S.grid.slice(), attack: S.attack, lines: S.lines, mistakes: S.mistakes.length, deviating: S.deviating,
    ids: S.ids.slice(), placed: new Set(S.placed) });

  // 도해 좌표 가이드 -> 현재 좌표 (필요한 행이 모두 남아 있고 연속 이동일 때만), 아니면 null
  function mapGuide(gp) {
    const d = S.ids.indexOf(gp.cells[0][1]) - gp.cells[0][1];
    if (S.ids.indexOf(gp.cells[0][1]) < 0) return null;
    for (const [, y] of gp.cells) if (S.ids.indexOf(y) < 0 || S.ids.indexOf(y) - y !== d) return null;
    return { ...gp, y: gp.y + d, cells: gp.cells.map(([x, y]) => [x, y + d]) };
  }
  const pathFor = (rows, gp) => { // 가이드 위치까지 도달 가능한 입력 경로 (스핀 라벨은 fumen 에 없으므로 none/mini/full 순으로 시도)
    if (G.fits(rows, gp.piece, gp.x, gp.y - 1, gp.r)) return null; // 공중 위치(아직 받쳐줄 칸이 없음)는 잠글 수 없다 — findPath 는 중간 상태도 돌려준다
    for (const spin of ['none', 'mini', 'full']) { const path = G.findPath(rows, gp.piece, { x: gp.x, y: gp.y, r: gp.r, spin }, rules); if (path) return path; }
    return null;
  };
  function stillSolvable(diagG, set) { // 도해 좌표계에서 diagG 를 놓은 뒤 남은 가이드가 모두 놓일 순서가 있는지
    let rs = startRows.slice();
    for (const k of S.placed) { const [x, id] = k.split(',').map(Number); while (rs.length <= id) rs.push(0); rs[id] |= 1 << x; }
    rs = G.rowsWith(rs, diagG.cells);
    const left = set.filter((g) => g !== diagG && !g.cells.some(([x, y]) => S.placed.has(key(x, y))));
    return G.solveOrder(rs, left, rules) !== null;
  }
  function pickGuide() { // 현재 보드에서 다음에 놓을 가이드 (현재 피스 또는 홀드/다음 피스)
    const g = S.game, rows = g.rows;
    for (let si = 0; si < guideSets.length; si++) {
      let k = unordered ? 0 : exactIndex(rows, states[si]);
      if (k < 0) k = 0;
      for (let i = k; i < guideSets[si].length; i++) {
        let gp = guideSets[si][i];
        if (unordered) {
          if (gp.cells.some(([x, y]) => S.placed.has(key(x, y)))) continue; // 이미 놓음
          gp = mapGuide(gp); if (!gp) continue;
        }
        if (!G.fits(rows, gp.piece, gp.x, gp.y, gp.r)) continue;
        if (gp.cells.some(([cx, cy]) => cy < rows.length && (rows[cy] >> cx) & 1)) continue;
        const direct = gp.piece === (g.piece && g.piece.t);
        const viaHold = !direct && !g.holdLocked && (gp.piece === g.hold || (g.hold === null && gp.piece === o.queue[g.qi]));
        if (!direct && !viaHold) continue;
        const path = pathFor(rows, gp);
        if (!path && unordered) continue; // 순서 무관 목표에서는 지금 도달 가능한 것만 제안
        if (unordered && !stillSolvable(guideSets[0][i], guideSets[si])) continue; // 이 피스를 먼저 놓으면 나머지를 못 놓게 되는 막다른 길은 제안하지 않는다
        return { gp, set: si, index: i, needsHold: viaHold, path };
      }
    }
    return null;
  }

  function onLock(rec, res) {
    let newlyBad = false;
    if (unordered) { // 행 id 환산은 클리어 전 ids 로 한다
      let bad = false;
      for (const [x, y] of rec.cells) { const k = key(x, S.ids[y]); S.placed.add(k); if (!F.has(k)) bad = true; }
      const gone = new Set(res.cleared_rows);
      const ids = S.ids.filter((_, y) => !gone.has(y));
      while (ids.length < H) ids.push(ids[ids.length - 1] + 1);
      S.ids = ids;
      newlyBad = bad && !S.deviating;
      S.deviating = [...S.placed].some((k) => !F.has(k));
    }
    G.applyColors(S.grid, rec.piece, res);
    S.attack += rec.attack; S.lines += rec.lines; S.placements.push(placementOf(rec)); S.hint = null;
    if (unordered) {
      if (newlyBad) {
        const exp = guideSets[0].find((g) => g.piece === rec.piece && !g.cells.some(([x, y]) => S.placed.has(key(x, y))));
        S.mistakes.push({ index: S.game.pieces - 1, expected: exp ? guideOut(exp) : null, actual: placementOf(rec) });
      }
      if (!S.deviating && S.placed.size === F.size) finish('success', 'complete');
    } else if (trackDeviation) {
      const dev = deviates(S.game.rows, states);
      if (dev && !S.deviating) {
        const k = exactIndex(rec.preRows, states[0]);
        S.mistakes.push({ index: S.game.pieces - 1, expected: k >= 0 && guideSets[0][k] ? guideOut(guideSets[0][k]) : null, actual: placementOf(rec) });
      }
      S.deviating = dev;
      if (!dev && isComplete(S.game.rows, states)) finish('success', 'complete');
    }
    S.stack.push(snap(S.game.snapshot()));
  }
  function finish(state, reason) {
    if (S.state !== 'playing') return;
    S.state = state; S.reason = reason; S.result = resultOf();
    if (o.onFinish && !S.finishedCb) { S.finishedCb = true; o.onFinish(toJSON()); }
  }
  function resultOf() {
    const sec = S.frames / 60;
    return { success: S.state === 'success', reason: S.reason, time_ms: Math.round(sec * 1000), pieces: S.game.pieces,
      pps: sec > 0 ? round2(S.game.pieces / sec) : 0, attack: round2(S.attack), lines: S.lines, undo_count: S.undoCount, mistakes: S.mistakes };
  }
  function toJSON() {
    return { schema: 'practice_session/1', mode: o.mode, queue: o.queue, seed: o.seed ?? 0,
      target: target ? { build_id: target.build_id || null, fumen: target.fumen || null, guide_pieces: (target.guide_pieces || []).map(guideOut), alternatives: target.alternatives || [] } : null,
      handling: { das: o.handling.das, arr: o.handling.arr, sdf: o.handling.sdf }, result: S.result || resultOf(), placements: S.placements };
  }

  // events: [{a, down, sub}] (sub 오름차순). 앱 액션(undo/restart/hint)은 keydown 에서 즉시 처리.
  function tick(events) {
    for (const e of events) {
      if (e.a === 'undo') { if (e.down) undo(); continue; }
      if (e.a === 'restart') { if (e.down) init(); continue; }
      if (e.a === 'hint') { if (e.down) hint(); continue; }
      if (S.state !== 'playing' || S.game.topout) continue;
      if (e.down) S.game.keydown(e.a, e.sub); else S.game.keyup(e.a, e.sub);
    }
    if (S.state !== 'playing') return;
    if (S.game.topout) return finish('fail', 'topout');
    S.game.endFrame(); S.frames++;
    if (S.state === 'playing' && S.game.topout) finish('fail', 'topout');
    else if (S.state === 'playing' && S.game.finished) {
      if (o.mode === 'build') finish('fail', 'queue_end'); else finish('success', 'queue_end');
    }
  }
  function undo() {
    if (S.stack.length <= 1) return false;
    S.stack.pop();
    const top = S.stack[S.stack.length - 1];
    S.game.restore(top.game); S.grid.set(top.grid); S.attack = top.attack; S.lines = top.lines; S.placements.length = top.game.pieces;
    S.mistakes.length = top.mistakes; S.deviating = top.deviating; S.ids = top.ids.slice(); S.placed = new Set(top.placed);
    S.state = 'playing'; S.reason = ''; S.result = null; S.hint = null; S.undoCount++;
    return true;
  }
  function hint() {
    const pk = pickGuide();
    S.hint = pk ? { none: false, placement: guideOut(pk.gp), needsHold: pk.needsHold, path: pk.path } : { none: true };
    return S.hint;
  }
  function ghostCells() { // 목표 고스트: 다음 가이드 + (좌표가 어긋나지 않는 경우) 남은 가이드 전체
    const pk = pickGuide();
    if (!pk) return { next: null, rest: [] };
    let rest = [];
    if (unordered) {
      rest = guideSets[0].filter((g) => g !== guideSets[0][pk.index] && !g.cells.some(([x, y]) => S.placed.has(key(x, y)))).map(mapGuide).filter(Boolean)
        .filter((g) => G.fits(S.game.rows, g.piece, g.x, g.y, g.r)).map((g) => g.cells);
    } else if (clean[pk.set]) {
      rest = guideSets[pk.set].slice(pk.index + 1).filter((g) => G.fits(S.game.rows, g.piece, g.x, g.y, g.r)).map((g) => g.cells);
    }
    return { next: pk.gp.cells, rest };
  }
  init();
  return {
    S, tick, undo, hint, restart: init, toJSON, ghostCells, guideCount: guideSets[0] ? guideSets[0].length : 0, trackDeviation,
    get timeMs() { return Math.round((S.frames / 60) * 1000); },
    onTrack() { return trackDeviation ? !S.deviating : null; },
    states,
  };
}
