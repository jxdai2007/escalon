// Tests for the SSE wire-format parser used by api.listEvents() to load
// stored event history for past completed runs. The /events endpoint serves
// events as a Server-Sent Events stream that closes after replay; the
// frontend reads the body and parses it back into LoopEvent objects.

import { strict as assert } from "node:assert";
import { test } from "node:test";

import { parseSseEvents } from "./api";

test("parseSseEvents: empty body yields empty array", () => {
  assert.deepEqual(parseSseEvents(""), []);
});

test("parseSseEvents: single data line is parsed as one event", () => {
  const body = `data: {"sequence_id":1,"ts":"2026-04-26T00:00:00Z","kind":"baseline_scored","data":{}}\r\n\r\n`;
  const events = parseSseEvents(body);
  assert.equal(events.length, 1);
  assert.equal(events[0].sequence_id, 1);
  assert.equal(events[0].kind, "baseline_scored");
});

test("parseSseEvents: multiple events separated by blank lines", () => {
  const body = [
    `data: {"sequence_id":1,"ts":"t","kind":"baseline_scored","data":{}}`,
    ``,
    `data: {"sequence_id":2,"ts":"t","kind":"rubric_evolved","data":{}}`,
    ``,
    `data: {"sequence_id":3,"ts":"t","kind":"reflection_emitted","data":{"summary":"x"}}`,
    ``,
  ].join("\n");
  const events = parseSseEvents(body);
  assert.equal(events.length, 3);
  assert.deepEqual(events.map((e) => e.kind), [
    "baseline_scored",
    "rubric_evolved",
    "reflection_emitted",
  ]);
});

test("parseSseEvents: handles \\r\\n line endings (sse_starlette default)", () => {
  const body = `data: {"sequence_id":1,"ts":"t","kind":"variant_accepted","data":{}}\r\n\r\ndata: {"sequence_id":2,"ts":"t","kind":"variant_rejected","data":{}}\r\n\r\n`;
  const events = parseSseEvents(body);
  assert.equal(events.length, 2);
  assert.equal(events[1].kind, "variant_rejected");
});

test("parseSseEvents: ignores comment lines (`:` prefix) and unknown fields", () => {
  const body = [
    `: keep-alive comment`,
    `event: message`,
    `data: {"sequence_id":1,"ts":"t","kind":"baseline_scored","data":{}}`,
    ``,
  ].join("\n");
  const events = parseSseEvents(body);
  assert.equal(events.length, 1);
  assert.equal(events[0].sequence_id, 1);
});

test("parseSseEvents: skips malformed JSON without throwing", () => {
  const body = [
    `data: not-json`,
    ``,
    `data: {"sequence_id":2,"ts":"t","kind":"baseline_scored","data":{}}`,
    ``,
  ].join("\n");
  const events = parseSseEvents(body);
  assert.equal(events.length, 1);
  assert.equal(events[0].sequence_id, 2);
});

test("parseSseEvents: tolerates trailing whitespace and missing final blank line", () => {
  const body = `data: {"sequence_id":1,"ts":"t","kind":"baseline_scored","data":{}}`;
  const events = parseSseEvents(body);
  assert.equal(events.length, 1);
  assert.equal(events[0].sequence_id, 1);
});
