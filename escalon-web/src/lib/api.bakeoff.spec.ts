import { strict as assert } from "node:assert";
import { test } from "node:test";
import { api } from "./api.ts";

test("api: bake-off methods exposed", () => {
  assert.equal(typeof api.getBakeoff, "function");
  assert.equal(typeof api.getBakeoffMatrix, "function");
  assert.equal(typeof api.getBakeoffCell, "function");
  assert.equal(typeof api.createBakeoff, "function");
  assert.equal(typeof api.runBakeoff, "function");
  assert.equal(typeof api.haltBakeoff, "function");
  assert.equal(typeof api.patchBakeoffTasks, "function");
  assert.equal(typeof api.expandTasks, "function");
  assert.equal(typeof api.listLoopsByBakeoff, "function");
});
