// Rule configuration (twin of core/rules.py). Defaults are a fallback (UNVERIFIED against real TETR.IO).
export const COMBO_TABLES = {
  'classic guideline': [0, 1, 1, 2, 2, 3, 3, 4, 4, 4, 5],
  'modern guideline': [0, 1, 1, 2, 2, 2, 3, 3, 3, 3, 3, 3, 4],
  none: [0],
};

const DEFAULTS = {
  kickset: 'SRS+', spin_mode: 'T-spins', allow180: true, combo_table: 'multiplier', b2b_chaining: false,
  b2b_charging: null, garbage_multiplier: 1.0, garbage_special_bonus: false, pc_garbage: 10, pc_b2b: 0,
  rounding: 'down', bagtype: '7-bag',
};

export function makeRules(d) {
  const r = { ...DEFAULTS };
  for (const k of Object.keys(DEFAULTS)) if (d && d[k] !== undefined) r[k] = d[k];
  return r;
}

// Map TETR.IO game options (field names from triangle.js types; real ttrm names UNVERIFIED).
export function rulesFromReplayOptions(o) {
  o = o || {};
  const kw = {};
  if ('kickset' in o) kw.kickset = o.kickset;
  if ('spinbonuses' in o) kw.spin_mode = o.spinbonuses;
  if ('allow180' in o) kw.allow180 = !!o.allow180;
  if ('combotable' in o) kw.combo_table = o.combotable;
  if ('b2bchaining' in o) kw.b2b_chaining = !!o.b2bchaining;
  if ('b2bcharging' in o) kw.b2b_charging = o.b2bcharging ? [o.b2bcharge_at ?? 4, o.b2bcharge_base ?? 0] : null;
  if ('garbagemultiplier' in o) kw.garbage_multiplier = Number(o.garbagemultiplier);
  if ('garbagespecialbonus' in o) kw.garbage_special_bonus = !!o.garbagespecialbonus;
  if ('allclears' in o && !o.allclears) kw.pc_garbage = 0;
  else if ('allclear_garbage' in o) kw.pc_garbage = o.allclear_garbage;
  if ('allclear_b2b' in o) kw.pc_b2b = o.allclear_b2b;
  if ('bagtype' in o) kw.bagtype = o.bagtype;
  return makeRules(kw);
}
