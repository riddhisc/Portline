# Hands-free updates (voice) in Driver mode

A driver taps the microphone and says what happened. Portline repeats the job back and records the step only
after the driver says "confirm" (or taps Confirm). Built for hands-free use in the cab or on the floor.

**How it works:** the browser's speech recognition turns speech into text; `apps/web/voice-core.js` (original site) or `apps/web-next/src/lib/voice.ts` (new app) decides what it
means (steps, job numbers, confirmation); the same code path as the on-screen buttons records the milestone, so voice
and touch behave identically. The browser speaks the replies.

## What you can say
Reached pickup, cargo loaded, departed pickup, reached port gate, delivered. To name a job: "job eighty six departed
pickup", "job two zero two six zero zero zero zero eight six", or spell a legacy reference. Then "confirm" or "cancel".
A few common Hinglish phrases work too (for example "load ho gaya", "nikal gaya", "haan", "nahi"). This is keyword
matching, not a language model.

## Safety rules (all tested)
- Nothing is recorded without an explicit confirmation, and the confirmation reads the job back.
- A confirmation expires after 30 seconds; a new step replaces a pending one.
- Negative sentences ("not delivered yet") and two steps in one sentence are refused.
- A job number that matches nothing is refused (it never falls back to the selected job).
- If two jobs match, the driver is asked to choose.
- The same step for the same job within 60 seconds is not sent twice.
- If the server cannot be reached, the driver is told and nothing is recorded or changed; the step can be retried at once.
- Events sent by voice carry `via: "voice"` and the transcript (first 200 characters) in their data.

## Honest limits
- Browser speech recognition is demo quality, works best in Chrome and Edge over HTTPS, and needs microphone permission.
  The browser may send audio to its own speech service.
- Spoken container numbers and long job numbers are the weak point; that is why every action is read back.
- Push-to-talk only; there is no wake word. A typed fallback is always available.
- The 44-case evaluation in `legacy/tests/voice.test.js` measures the command logic on transcripts as a recogniser might
  return them. It does not measure microphone or recogniser accuracy. Run it with `node legacy/tests/voice.test.js`.

## New web app (`apps/web-next`)
The same rules are ported to TypeScript with a few differences: drivers cannot record the ops-only "port gate" step by voice,
"reached destination" is understood, and the event sent to the API records that it came by voice (`via: "voice"`) with the
spoken command. Its 53 tests are in `apps/web-next/src/lib/voice.test.ts`. They measure the command logic only. Microphone and
recogniser accuracy were not tested on real phones.
