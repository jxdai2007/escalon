// Empty-state copy for EventTicker. For live runs we hint that an event will
// arrive soon ("waiting"); for halted/past runs we say so explicitly so the
// user knows nothing is going to appear.

import { strict as assert } from "node:assert";
import { test } from "node:test";

import { emptyStateCopy } from "./EventTicker";

test("emptyStateCopy: live runs show 'waiting' message", () => {
  assert.equal(emptyStateCopy(true), "waiting for first event…");
});

test("emptyStateCopy: halted runs say events are not recorded", () => {
  const copy = emptyStateCopy(false);
  assert.match(copy, /no events/i);
  assert.match(copy, /this run/i);
  assert.doesNotMatch(copy, /yet/);
});
