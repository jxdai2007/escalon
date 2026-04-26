import { strict as assert } from "node:assert";
import { test } from "node:test";

import {
  resolveRunIds,
  type ResolveRunInput,
  type ResolveRunIds,
} from "./run-entity.ts";

test("resolveRunIds: bakeoff lookup hit returns canonical pair", () => {
  const input: ResolveRunInput = {
    urlId: "bk-1",
    bakeoff: { id: "bk-1", status: "complete" },
    loop: null,
    bakeoffError: null,
    loopError: null,
  };
  const result: ResolveRunIds = resolveRunIds(input);
  assert.equal(result.kind, "bakeoff");
  if (result.kind === "bakeoff") {
    assert.equal(result.bakeoff_id, "bk-1");
    assert.equal(result.loop_id, null);
  }
});

test("resolveRunIds: bakeoff 404, loop hit returns derived bakeoff_id", () => {
  const input: ResolveRunInput = {
    urlId: "lp-9",
    bakeoff: null,
    loop: { id: "lp-9", bakeoff_id: "bk-2", status: "halted" },
    bakeoffError: { kind: "not_found" },
    loopError: null,
  };
  const result: ResolveRunIds = resolveRunIds(input);
  assert.equal(result.kind, "loop");
  if (result.kind === "loop") {
    assert.equal(result.bakeoff_id, "bk-2");
    assert.equal(result.loop_id, "lp-9");
  }
});

test("resolveRunIds: bakeoff 404, loop 404 returns not_found", () => {
  const input: ResolveRunInput = {
    urlId: "x-0",
    bakeoff: null,
    loop: null,
    bakeoffError: { kind: "not_found" },
    loopError: { kind: "not_found" },
  };
  const result: ResolveRunIds = resolveRunIds(input);
  assert.equal(result.kind, "not_found");
});

test("resolveRunIds: bakeoff 5xx (non-404) does NOT fall through to loop lookup", () => {
  const input: ResolveRunInput = {
    urlId: "bk-x",
    bakeoff: null,
    loop: null,
    bakeoffError: { kind: "error", message: "500 Internal" },
    loopError: null,
  };
  const result: ResolveRunIds = resolveRunIds(input);
  assert.equal(result.kind, "error");
});

test("resolveRunIds: loop without bakeoff_id renders kind=loop with bakeoff_id=null", () => {
  const input: ResolveRunInput = {
    urlId: "lp-orphan",
    bakeoff: null,
    loop: { id: "lp-orphan", bakeoff_id: null, status: "halted" },
    bakeoffError: { kind: "not_found" },
    loopError: null,
  };
  const result: ResolveRunIds = resolveRunIds(input);
  assert.equal(result.kind, "loop");
  if (result.kind === "loop") {
    assert.equal(result.bakeoff_id, null);
    assert.equal(result.loop_id, "lp-orphan");
  }
});
