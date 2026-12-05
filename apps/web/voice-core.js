/*
 * Portline voice core: turns what a driver says into a safe, confirmed action.
 *
 * Pure logic only (no microphone, no DOM), so it can be tested with Node. The browser's Web Speech API
 * supplies the transcript; this file decides what it means. Nothing is ever recorded without an explicit
 * "confirm", every confirmation reads the job back, and unclear input is refused, not guessed.
 *
 * Supports English with a small set of common Hinglish phrases (keyword matching, not a language model).
 * Demo quality: browser speech recognition is not production telephony.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.PLVoice = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var STAGE_LABELS = {
    reached_pickup: 'Reached pickup',
    loaded: 'Cargo loaded',
    departed: 'Departed pickup',
    port_gate: 'Reached port gate',
    delivered: 'Delivered'
  };

  // Order matters only for reporting; if more than one stage is heard the request is refused.
  var STAGE_PHRASES = [
    ['port_gate', ['port gate', 'reached port', 'at port', 'at the gate', 'at gate', 'gate in', 'gate par', 'gate pe', 'port pahunch']],
    ['reached_pickup', ['reached pickup', 'reach pickup', 'reached the pickup', 'reach the pickup', 'arrived pickup', 'arrived at pickup',
      'at pickup', 'at the pickup', 'pickup par', 'pickup pe', 'pickup pahunch', 'reached loading']],
    ['loaded', ['loaded', 'loading done', 'loading complete', 'loading completed', 'load complete', 'load ho gaya', 'bhar liya', 'maal chadh']],
    ['departed', ['departed', 'left pickup', 'left the pickup', 'on the way', 'on my way', 'started trip', 'start trip', 'nikal gaya', 'nikla', 'chal pada', 'rawana']],
    ['delivered', ['delivered', 'delivery done', 'delivery complete', 'delivery completed', 'dropped off', 'unloaded', 'deliver ho gaya', 'delivery ho gayi', 'utaar diya']]
  ];

  var CONFIRM_WORDS = ['confirm', 'confirmed', 'yes', 'yeah', 'yep', 'correct', 'go ahead', 'do it', 'haan', 'han', 'ha', 'theek hai', 'thik hai', 'kar do', 'ok', 'okay'];
  var CANCEL_WORDS = ['cancel', 'no', 'nope', 'stop', 'wrong', 'abort', 'nahi', 'nahin', 'mat karo', 'rehne do', 'ruko'];
  var STATUS_WORDS = ['status', 'where is', 'what next', 'what is next', 'kya status', 'update me'];
  var HELP_WORDS = ['help', 'what can i say', 'commands'];
  var NEGATIONS = ['not', 'never', 'didn t', 'did not', 'haven t', 'have not', 'isn t', 'is not', 'nahi', 'nahin', 'not yet'];

  var UNITS = { zero: 0, oh: 0, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9,
    ten: 10, eleven: 11, twelve: 12, thirteen: 13, fourteen: 14, fifteen: 15, sixteen: 16, seventeen: 17, eighteen: 18, nineteen: 19 };
  var TENS = { twenty: 20, thirty: 30, forty: 40, fourty: 40, fifty: 50, sixty: 60, seventy: 70, eighty: 80, ninety: 90 };
  var ORDINALS = { first: 0, one: 0, '1': 0, second: 1, two: 1, '2': 1, third: 2, three: 2, '3': 2 };

  var PENDING_MS = 30000;
  var DUPLICATE_MS = 60000;

  function normalize(text) {
    var t = String(text || '').toLowerCase();
    t = t.replace(/[\u2019']/g, ' ').replace(/[^a-z0-9\u0900-\u097f ]+/g, ' ');
    t = t.replace(/\bpick up\b/g, 'pickup').replace(/\bportgate\b/g, 'port gate');
    return t.replace(/\s+/g, ' ').trim();
  }

  function hasWord(norm, phrase) {
    return (' ' + norm + ' ').indexOf(' ' + phrase + ' ') !== -1;
  }
  function hasAny(norm, list) {
    for (var i = 0; i < list.length; i++) if (hasWord(norm, list[i])) return true;
    return false;
  }

  function isNumToken(tok) {
    return /^\d+$/.test(tok) || tok in UNITS || tok in TENS || tok === 'double' || tok === 'triple';
  }

  // "two zero double six eighty six" -> ["2066" + "86"] spans of digits, one string per run of number words.
  function numberSpans(norm) {
    var toks = norm.split(' ');
    var spans = [];
    var i = 0;
    while (i < toks.length) {
      if (!isNumToken(toks[i])) { i++; continue; }
      var out = '';
      var count = 0;
      var onlyOh = true;
      while (i < toks.length && isNumToken(toks[i])) {
        var t = toks[i];
        if (/^\d+$/.test(t)) { out += t; onlyOh = false; count++; i++; continue; }
        if (t === 'double' || t === 'triple') {
          var rep = t === 'double' ? 2 : 3;
          var nxt = toks[i + 1];
          if (nxt !== undefined && (/^\d$/.test(nxt) || (nxt in UNITS && UNITS[nxt] < 10))) {
            var d = /^\d$/.test(nxt) ? nxt : String(UNITS[nxt]);
            for (var r = 0; r < rep; r++) out += d;
            onlyOh = false; count++; i += 2; continue;
          }
          i++; continue;
        }
        if (t in TENS) {
          var v = TENS[t];
          var n2 = toks[i + 1];
          if (n2 !== undefined && n2 in UNITS && UNITS[n2] >= 1 && UNITS[n2] <= 9) { v += UNITS[n2]; i += 2; } else { i++; }
          out += String(v); onlyOh = false; count++; continue;
        }
        // units and teens
        if (t !== 'oh') onlyOh = false;
        out += String(UNITS[t]); count++; i++;
      }
      if (out && !(count === 1 && onlyOh)) spans.push(out);
    }
    return spans;
  }

  // Letters and digits spelled one by one ("e 7 9 2 c 6") for legacy references such as JOB-E792C6.
  function spelledCodes(norm) {
    var toks = norm.split(' ');
    var codes = [];
    var cur = '';
    for (var i = 0; i < toks.length; i++) {
      var t = toks[i];
      if (/^[a-z]$/.test(t)) cur += t.toUpperCase();
      else if (/^\d$/.test(t)) cur += t;
      else if (t in UNITS && UNITS[t] < 10) cur += String(UNITS[t]);
      else { if (cur.length >= 3) codes.push(cur); cur = ''; }
    }
    if (cur.length >= 3) codes.push(cur);
    return codes;
  }

  function jobLabel(j) { return String(j.job_ref || j.ref || ''); }

  // Returns candidates with score; >= 70 means the speaker named the job.
  function matchJobs(text, jobs) {
    var norm = normalize(text);
    var mentionsJob = /\b(job|ref|reference|shipment|order)\b/.test(norm);
    var spans = mentionsJob ? numberSpans(norm) : [];
    var codes = mentionsJob ? spelledCodes(norm) : [];
    var customerTokens = norm.split(' ').filter(function (w) { return w.length >= 4; });
    var out = [];
    for (var k = 0; k < jobs.length; k++) {
      var j = jobs[k];
      var jr = String(j.job_ref || '');
      var digits = jr.replace(/\D/g, '');
      var suffix = jr ? parseInt(jr.split('-').pop(), 10) : NaN;
      var code = String(j.ref || '').toUpperCase().replace(/^JOB-/, '').replace(/[^A-Z0-9]/g, '');
      var best = 0;
      for (var s = 0; s < spans.length; s++) {
        var sp = spans[s];
        if (digits && sp === digits) best = Math.max(best, 100);
        else if (!isNaN(suffix) && sp.length >= 1 && parseInt(sp, 10) === suffix) best = Math.max(best, 90);
        else if (digits && sp.length >= 3 && digits.slice(-sp.length) === sp) best = Math.max(best, 80);
      }
      for (var c = 0; c < codes.length; c++) {
        if (code && codes[c] === code) best = Math.max(best, 100);
        else if (code && codes[c].length >= 3 && code.slice(-codes[c].length) === codes[c]) best = Math.max(best, 70);
      }
      if (!best && j.cust) {
        var cn = ' ' + normalize(j.cust) + ' ';
        for (var w = 0; w < customerTokens.length; w++) {
          if (cn.indexOf(' ' + customerTokens[w] + ' ') !== -1 && !(customerTokens[w] in UNITS)) { best = 30; break; }
        }
      }
      if (best) out.push({ job: j, score: best });
    }
    out.sort(function (a, b) { return b.score - a.score; });
    return out;
  }

  function stagesHeard(norm) {
    var found = [];
    for (var i = 0; i < STAGE_PHRASES.length; i++) {
      var phrases = STAGE_PHRASES[i][1];
      for (var p = 0; p < phrases.length; p++) {
        if (hasWord(norm, phrases[p])) { found.push(STAGE_PHRASES[i][0]); break; }
      }
    }
    return found;
  }

  function parseIntent(text) {
    var norm = normalize(text);
    if (!norm) return { type: 'empty' };
    var stages = stagesHeard(norm);
    if (stages.length > 1) return { type: 'multiple', stages: stages };
    var negated = hasAny(norm, NEGATIONS);
    if (stages.length === 1) return { type: 'milestone', stage: stages[0], negated: negated };
    var confirm = hasAny(norm, CONFIRM_WORDS);
    var cancel = hasAny(norm, CANCEL_WORDS);
    if (cancel && !confirm) return { type: 'cancel' };
    if (confirm && !cancel) return { type: 'confirm' };
    if (hasAny(norm, STATUS_WORDS)) return { type: 'status' };
    if (hasAny(norm, HELP_WORDS)) return { type: 'help' };
    var words = norm.split(' ');
    for (var i = 0; i < words.length; i++) {
      if (words[i] in ORDINALS) return { type: 'choice', index: ORDINALS[words[i]] };
    }
    return { type: 'unknown' };
  }

  function speakableRef(label) {
    var tail = String(label).replace(/[^A-Za-z0-9]/g, '').slice(-4).split('').join(' ');
    return 'job ending ' + tail;
  }

  /*
   * createSession(options)
   *   jobs()        -> array of active jobs: { ref, job_ref, cust, origin, dest, status }
   *   current()     -> the job ref currently selected on screen (or '')
   *   now()         -> milliseconds (default Date.now), injectable for tests
   * session.handle(text) -> { intent, say, speak, pending, execute, choices }
   *   execute is set ONLY after an explicit confirmation: { ref, label, stage, stageLabel, transcript }.
   */
  function createSession(options) {
    options = options || {};
    var nowFn = options.now || Date.now;
    var pending = null;      // { ref, label, cust, stage, expires }
    var choosing = null;     // { stage, options: [job], expires }
    var lastDone = null;     // { ref, stage, at }

    function activeJobs() { return (options.jobs && options.jobs()) || []; }
    function findByRef(ref) {
      var js = activeJobs();
      for (var i = 0; i < js.length; i++) if (js[i].ref === ref) return js[i];
      return null;
    }
    function confirmPrompt(job, stage) {
      var label = jobLabel(job);
      pending = { ref: job.ref, label: label, cust: job.cust || '', stage: stage, expires: nowFn() + PENDING_MS };
      choosing = null;
      var who = job.cust ? ', ' + job.cust : '';
      return {
        intent: 'confirm_needed',
        say: 'Mark "' + STAGE_LABELS[stage] + '" for ' + label + who + '? Say confirm or cancel.',
        speak: 'Mark ' + STAGE_LABELS[stage] + ' for ' + speakableRef(label) + '? Say confirm or cancel.',
        pending: describe(pending)
      };
    }
    function describe(p) { return p ? { ref: p.ref, label: p.label, stage: p.stage, stageLabel: STAGE_LABELS[p.stage] } : null; }
    function reply(intent, say, extra) {
      var r = { intent: intent, say: say, speak: say, pending: describe(pending), execute: null, choices: null };
      if (extra) for (var k in extra) r[k] = extra[k];
      return r;
    }
    function expire() {
      var t = nowFn();
      if (pending && t > pending.expires) pending = null;
      if (choosing && t > choosing.expires) choosing = null;
    }

    function handle(text) {
      expire();
      var intent = parseIntent(text);
      var jobs = activeJobs();

      if (intent.type === 'empty') return reply('empty', "I didn't catch that. Tap the microphone and try again.");
      if (intent.type === 'multiple') {
        return reply('multiple', 'I heard more than one step. Please say one at a time, for example: ' + STAGE_LABELS[intent.stages[0]] + '.');
      }

      if (intent.type === 'milestone') {
        if (intent.negated) {
          pending = null;
          return reply('negated', 'I heard a "not". Nothing was recorded. Say the step without "not" when it has happened.');
        }
        if (!jobs.length) return reply('no_jobs', 'There are no active jobs to update.');
        var matches = matchJobs(text, jobs);
        var named = matches.filter(function (m) { return m.score >= 70; });
        var topScore = named.length ? named[0].score : 0;
        var top = named.filter(function (m) { return m.score === topScore; });
        if (top.length > 1) {
          choosing = { stage: intent.stage, options: top.slice(0, 3).map(function (m) { return m.job; }), expires: nowFn() + PENDING_MS };
          pending = null;
          var listed = choosing.options.map(function (j, i) { return (i + 1) + ': ' + jobLabel(j); }).join('; ');
          return reply('choose_job', 'Which job? ' + listed + '. Say first, second or third.',
            { choices: choosing.options.map(function (j) { return { ref: j.ref, label: jobLabel(j) }; }) });
        }
        if (top.length === 1) return confirmPrompt(top[0].job, intent.stage);
        var norm = normalize(text);
        var spokeAnId = /\b(job|ref|reference|shipment|order)\b/.test(norm) && (numberSpans(norm).length || spelledCodes(norm).length);
        if (spokeAnId) {
          pending = null;
          return reply('unknown_job', 'I could not find that job among your active jobs. Nothing was recorded.');
        }
        var named30 = matches.filter(function (m) { return m.score < 70; });
        var current = findByRef(options.current && options.current());
        if (current) return confirmPrompt(current, intent.stage);
        if (jobs.length === 1) return confirmPrompt(jobs[0], intent.stage);
        if (named30.length === 1) return confirmPrompt(named30[0].job, intent.stage);
        return reply('which_job', 'Which job? Say the job number, for example: job eighty six.');
      }

      if (intent.type === 'choice' && choosing) {
        var picked = choosing.options[intent.index];
        if (!picked) return reply('choose_job', 'Please say first, second or third.');
        return confirmPrompt(picked, choosing.stage);
      }

      if (intent.type === 'confirm') {
        if (!pending) return reply('nothing_to_confirm', 'There is nothing to confirm.');
        var p = pending;
        var t = nowFn();
        if (lastDone && lastDone.ref === p.ref && lastDone.stage === p.stage && t - lastDone.at < DUPLICATE_MS) {
          pending = null;
          return reply('duplicate', STAGE_LABELS[p.stage] + ' was already recorded for ' + p.label + ' a moment ago. Nothing new was sent.');
        }
        lastDone = { ref: p.ref, stage: p.stage, at: t };
        pending = null;
        return {
          intent: 'execute',
          say: 'Recording "' + STAGE_LABELS[p.stage] + '" for ' + p.label + '...',
          speak: 'Recording ' + STAGE_LABELS[p.stage] + '.',
          pending: null,
          choices: null,
          execute: { ref: p.ref, label: p.label, stage: p.stage, stageLabel: STAGE_LABELS[p.stage], transcript: String(text || '') }
        };
      }

      if (intent.type === 'cancel') {
        var had = !!(pending || choosing);
        pending = null; choosing = null;
        return reply('cancel', had ? 'Cancelled. Nothing was recorded.' : 'Nothing to cancel.');
      }

      if (intent.type === 'status') {
        var cur = findByRef(options.current && options.current()) || (jobs.length === 1 ? jobs[0] : null);
        if (!cur) return reply('status', jobs.length ? 'You have ' + jobs.length + ' active jobs. Select one first.' : 'There are no active jobs.');
        return reply('status', jobLabel(cur) + ' is ' + (cur.status || 'active') + '.', { speak: speakableRef(jobLabel(cur)) + ' is ' + (cur.status || 'active') + '.' });
      }

      if (intent.type === 'help') {
        return reply('help', 'Say a step: reached pickup, cargo loaded, departed pickup, reached port gate or delivered. I will ask you to confirm.');
      }

      return reply('unknown', 'Sorry, I did not understand. Try: "departed pickup", "reached port gate" or "delivered".');
    }

    return {
      handle: handle,
      undoLast: function () { lastDone = null; },
      state: function () { return { pending: describe(pending), choosing: !!choosing }; }
    };
  }

  return {
    STAGE_LABELS: STAGE_LABELS,
    normalize: normalize,
    numberSpans: numberSpans,
    spelledCodes: spelledCodes,
    matchJobs: matchJobs,
    parseIntent: parseIntent,
    createSession: createSession
  };
});
