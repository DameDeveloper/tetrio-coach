// 보조 스크립트(테스트 아님): tetris-fumen(npm, 개발 전용 오라클)으로 fumen 문자열들을 디코드해 JSON 으로 출력.
// 사용: node tests/js/fumen_dump.mjs <fumen 목록 JSON 파일>   (tools/oracle 에서 npm i 필요)
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const require = createRequire(path.join(root, 'tools', 'oracle', 'x.js'));
const { decoder } = require('tetris-fumen');
const list = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const out = list.map((f) => {
  try {
    return decoder.decode(f).map((pg) => {
      const rows = [];
      for (let y = 0; y < 23; y++) { let m = 0; for (let x = 0; x < 10; x++) if (pg.field.at(x, y) !== '_') m |= 1 << x; rows.push(m); }
      const op = pg.operation ? { piece: pg.operation.type, x: pg.operation.x, y: pg.operation.y, r: { spawn: 0, right: 1, reverse: 2, left: 3 }[pg.operation.rotation] } : null;
      return { rows, op };
    });
  } catch (e) { return { error: String(e) }; }
});
process.stdout.write(JSON.stringify(out));
