// Voice command logic for Portline driver mode (apps/web/voice-core.js). Run: node tests/voice.test.js
// The evaluation set below uses transcripts as a browser speech recogniser might return them. It measures the
// command logic, not the accuracy of the microphone or the recogniser.
const path = require('path');
const V = require(path.join(__dirname, '..', '..', 'apps', 'web', 'voice-core.js'));

let fail = 0;
function chk(name, cond) { console.log((cond ? 'PASS ' : 'FAIL ') + name); if (!cond) fail++; }

const J1 = { ref: 'JOB-E792C6', job_ref: 'JOB-2026-000086', cust: 'Sahyadri Exports Pvt Ltd', status: 'Ordered' };
const J2 = { ref: 'IMP-1042', job_ref: 'JOB-2026-000087', cust: 'Vega Auto Parts', status: 'In transit' };
const J3 = { ref: 'EXP-2210', job_ref: 'JOB-2026-000186', cust: 'Konkan Spices', status: 'Ordered' };
const A = { ref: 'A-1', job_ref: 'JOB-2026-000086', cust: 'North Cargo', status: 'Ordered' };
const B = { ref: 'B-1', job_ref: 'JOB-2025-000086', cust: 'South Cargo', status: 'Ordered' };

function session(jobs, current, clock) {
  return V.createSession({ jobs: () => jobs, current: () => current, now: () => clock.t });
}

// ---------- unit checks
chk('normalize: punctuation, case and "pick up"', V.normalize('Pick-up!  DEPARTED.') === 'pickup departed');
chk('numbers: "double zero eight six" -> 0086', JSON.stringify(V.numberSpans('double zero eight six')) === '["0086"]');
chk('numbers: "twenty six" -> 26', JSON.stringify(V.numberSpans('twenty six')) === '["26"]');
chk('numbers: "one eighty six" -> 186', JSON.stringify(V.numberSpans('job one eighty six')) === '["186"]');
chk('numbers: "triple five" -> 555', JSON.stringify(V.numberSpans('triple five')) === '["555"]');
chk('numbers: a lone "oh" is not a number', V.numberSpans('oh').length === 0);
chk('spelled code: e seven nine two c six', V.spelledCodes('e seven nine two c six')[0] === 'E792C6');

// ---------- evaluation set: [name, jobs, current, steps]  step = [utterance, expectedIntent, extra checks]
const cases = [];
function C(name, jobs, current, steps) { cases.push({ name, jobs, current, steps }); }
const std = [J1, J2, J3];

// milestones in English (current job J1)
[
  ['departed pickup', 'departed'], ['I have departed from the pickup', 'departed'], ['Departed pickup!', 'departed'],
  ['DEPARTED PICKUP', 'departed'], ['on the way', 'departed'], ['Reached port gate', 'port_gate'],
  ['we are at the gate', 'port_gate'], ['delivered', 'delivered'], ['delivery done', 'delivered'],
  ['cargo loaded', 'loaded'], ['loading complete', 'loaded'], ['reached pick up', 'reached_pickup'],
  ['reach the pickup', 'reached_pickup'], ['okay delivered', 'delivered'], ['yes departed pickup', 'departed'],
  // Hinglish keywords
  ['load ho gaya', 'loaded'], ['nikal gaya', 'departed'], ['deliver ho gaya', 'delivered'],
  ['gate par pahunch gaya', 'port_gate'], ['pickup par pahunch gaya', 'reached_pickup']
].forEach(([u, stage]) => C('milestone: "' + u + '"', std, J1.ref, [[u, 'confirm_needed', r => r.pending && r.pending.stage === stage && r.pending.ref === J1.ref]]));

// naming a job
C('id: "job eighty six departed pickup" picks JOB ...86 even if another is selected', std, J2.ref,
  [['job eighty six departed pickup', 'confirm_needed', r => r.pending.ref === J1.ref]]);
C('id: "departed pickup for job one eighty six" picks ...186', std, J1.ref,
  [['departed pickup for job one eighty six', 'confirm_needed', r => r.pending.ref === J3.ref]]);
C('id: full digits', std, J2.ref,
  [['job two zero two six zero zero zero zero eight six delivered', 'confirm_needed', r => r.pending.ref === J1.ref]]);
C('id: "job 87 loaded"', std, J1.ref, [['job 87 loaded', 'confirm_needed', r => r.pending.ref === J2.ref]]);
C('id: spelled legacy reference', std, J2.ref,
  [['job e seven nine two c six reached pickup', 'confirm_needed', r => r.pending.ref === J1.ref]]);
C('id: unknown job is refused, not replaced by the selected job', std, J1.ref,
  [['job 999 departed pickup', 'unknown_job', r => !r.pending && !r.execute]]);

// ambiguity
C('ambiguous job number asks which one, then second picks B', [A, B], A.ref, [
  ['job eighty six departed pickup', 'choose_job', r => r.choices && r.choices.length === 2],
  ['second', 'confirm_needed', r => r.pending.ref === B.ref && r.pending.stage === 'departed']]);

// confirmation flows
C('confirm executes', std, J1.ref, [['departed pickup', 'confirm_needed'], ['confirm', 'execute', r => r.execute && r.execute.ref === J1.ref && r.execute.stage === 'departed']]);
C('"yes" executes', std, J1.ref, [['departed pickup', 'confirm_needed'], ['yes', 'execute']]);
C('"haan" executes (Hinglish)', std, J1.ref, [['delivered', 'confirm_needed'], ['haan', 'execute', r => r.execute.stage === 'delivered']]);
C('cancel discards, then confirm has nothing to do', std, J1.ref, [['departed pickup', 'confirm_needed'], ['cancel', 'cancel'], ['confirm', 'nothing_to_confirm', r => !r.execute]]);
C('"nahi" cancels', std, J1.ref, [['delivered', 'confirm_needed'], ['nahi', 'cancel']]);
C('a new step replaces the pending one', std, J1.ref, [
  ['departed pickup', 'confirm_needed'], ['delivered', 'confirm_needed', r => r.pending.stage === 'delivered'],
  ['confirm', 'execute', r => r.execute.stage === 'delivered']]);
C('confirm with nothing pending does nothing', std, J1.ref, [['confirm', 'nothing_to_confirm', r => !r.execute]]);

// safety
C('negation is refused', std, J1.ref, [['not delivered yet', 'negated', r => !r.pending && !r.execute]]);
C('two steps in one sentence are refused', std, J1.ref, [['loaded and departed', 'multiple', r => !r.pending]]);
C('gibberish is not guessed', std, J1.ref, [['banana phone', 'unknown', r => !r.pending && !r.execute]]);
C('empty input', std, J1.ref, [['', 'empty']]);
C('no active jobs', [], '', [['departed pickup', 'no_jobs']]);
C('several jobs and none selected asks which job', std, '', [['departed pickup', 'which_job', r => !r.pending]]);
C('a single active job is used when none is selected', [J2], '', [['departed pickup', 'confirm_needed', r => r.pending.ref === J2.ref]]);
C('status question', std, J1.ref, [['what is the status', 'status', r => r.say.indexOf('JOB-2026-000086') !== -1]]);
C('help', std, J1.ref, [['help', 'help']]);
C('read-back speaks the job ending digits', std, J1.ref, [['departed pickup', 'confirm_needed', r => r.speak.indexOf('job ending 0 0 8 6') !== -1 && r.say.indexOf('JOB-2026-000086') !== -1]]);

let passed = 0;
for (const c of cases) {
  const clock = { t: 1000000 };
  const s = session(c.jobs, c.current, clock);
  let ok = true;
  for (const [utt, intent, extra] of c.steps) {
    const r = s.handle(utt);
    if (r.intent !== intent) ok = false;
    else if (extra && !extra(r)) ok = false;
    clock.t += 5000;
  }
  if (ok) passed++;
  chk('eval: ' + c.name, ok);
}

// time-based rules
{
  const clock = { t: 5000000 };
  const s = session(std, J1.ref, clock);
  s.handle('departed pickup');
  clock.t += 31000;
  const r = s.handle('confirm');
  chk('pending confirmation expires after 30 seconds', r.intent === 'nothing_to_confirm' && !r.execute);
}
{
  const clock = { t: 9000000 };
  const s = session(std, J1.ref, clock);
  s.handle('departed pickup'); const first = s.handle('confirm');
  clock.t += 10000;
  s.handle('departed pickup'); const second = s.handle('confirm');
  clock.t += 61000;
  s.handle('departed pickup'); const third = s.handle('confirm');
  chk('duplicate within 60 seconds is blocked', first.intent === 'execute' && second.intent === 'duplicate' && !second.execute);
  chk('same step is allowed again after 60 seconds', third.intent === 'execute');
}

console.log('Voice command evaluation: ' + passed + '/' + cases.length + ' correct (' + Math.round(100 * passed / cases.length) + '%)');
process.exit(fail ? 1 : 0);
