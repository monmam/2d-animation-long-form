import test from "node:test";
import assert from "node:assert/strict";
import { scene, topicBatches } from "./prompts.js";

test("topic ideation fans out into three distinct parallel batches", () => {
  const batches = topicBatches("short", ["Old story"]);
  assert.equal(batches.length, 3);
  assert.ok(batches.every((prompt) => prompt.includes("Suggest 2 different topics")));
  assert.ok(batches.every((prompt) => prompt.includes("Old story")));
  assert.equal(new Set(batches).size, 3);
});

test("scene retry includes the safety validator rejection and demands clean code", () => {
  const prompt = scene("test_scene", "a bank in 1995", "", "scene code may only draw; forbidden: __import__");
  assert.ok(prompt.includes("PREVIOUS ATTEMPT WAS REJECTED BY THE LOCAL SAFETY CHECK"));
  assert.ok(prompt.includes("forbidden: __import__"));
  assert.ok(prompt.includes("Regenerate the complete scene from scratch"));
});
