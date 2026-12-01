import {Engine, Tetromino} from '@haelp/teto/engine';
const mk = (o={}) => new Engine({
  queue:{seed:1,type:'7-bag',minLength:10},
  board:{width:10,height:20,buffer:20},
  kickTable:'SRS+',
  options:{spinBonuses:'T-spins',comboTable:'multiplier',garbageTargetBonus:'none',clutch:false,garbageBlocking:'none',stock:0,...(o.options||{})},
  gravity:{value:0.02,increase:0,marginTime:0},
  garbage:{cap:{value:8,marginTime:0,increase:0,absolute:0,max:40},messiness:{change:0,within:0,nosame:false,timeout:0,center:false},garbage:{speed:20,holeSize:1},multiplier:{value:1,increase:0,marginTime:0},bombs:false,seed:1,boardWidth:10,rounding:'down',openerPhase:0,specialBonus:false},
  handling:{arr:0,das:5,dcd:0,sdf:41,safelock:false,cancel:false,may20g:true,irs:'off',ihs:'off'},
  pc:{garbage:10,b2b:0},
  b2b:{chaining:false,charging:false,...(o.b2b||{})},
  misc:{movement:{infinite:false,lockResets:15,lockTime:30,may20G:true},allowed:{spin180:true,hardDrop:true,hold:true,undo:false,retry:false},infiniteHold:false,stride:false},
});
const e = mk();
console.log(Object.keys(e), e.falling.symbol, e.falling.location, e.falling.rotation, e.board.state.length, e.board.state[0].length);
const r = e.rotateCW(); console.log('rot', r, e.lastSpin, e.falling.location, e.falling.rotation);
const l = e.hardDrop(); console.log(JSON.stringify(l).slice(0,400));
