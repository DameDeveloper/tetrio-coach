// Module worker: new Worker('/js/workers/botworker.js', {type:'module'}). Protocol: webapp/js/solver/service.js.
// Weights: send {type:'init', weights:<object or URL of solver/weights.json>}; the server decides the URL (P2).
import { createService } from '../solver/service.js';

const handle = createService((m) => self.postMessage(m));
self.onmessage = (e) => { handle(e.data); };
