import test from "node:test";
import assert from "node:assert/strict";
import { MAX_PARALLEL_TABS, parallelTaskCount } from "./parallelism.mjs";

test("scene tabs match the scene count up to the ten-tab memory limit", () => {
  assert.equal(MAX_PARALLEL_TABS, 10);
  assert.equal(parallelTaskCount(0), 0);
  assert.equal(parallelTaskCount(5), 5);
  assert.equal(parallelTaskCount(7), 7);
  assert.equal(parallelTaskCount(10), 10);
  assert.equal(parallelTaskCount(11), 10);
});
