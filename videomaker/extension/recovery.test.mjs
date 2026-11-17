import test from "node:test";
import assert from "node:assert/strict";
import { recoverInterruptedState } from "./recovery.mjs";

test("reopening during build preserves the project and completed scenes for resuming", () => {
  const state = {
    step: 3,
    script: "approved narration",
    title: "Approved title",
    proj: { shots: [{ kind: "scene", set: "one_old_scene" }] },
    needs: [{ name: "one_old_scene" }],
    posted: "old-signature",
    projSig: "old-signature",
    scenesDone: ["one_old_scene"],
    visualFeedback: "keep my feedback",
  };
  const recovered = recoverInterruptedState(state);
  assert.equal(recovered.script, "approved narration");
  assert.equal(recovered.title, "Approved title");
  assert.equal(recovered.visualFeedback, "keep my feedback");
  assert.deepEqual(recovered.proj, state.proj);
  assert.deepEqual(recovered.needs, state.needs);
  assert.equal(recovered.posted, state.posted);
  assert.equal(recovered.projSig, state.projSig);
  assert.deepEqual(recovered.scenesDone, ["one_old_scene"]);
});

test("reopening outside the build step leaves resumable state unchanged", () => {
  const state = { step: 5, script: "approved narration", proj: { shots: [] }, posted: "same" };
  assert.equal(recoverInterruptedState(state), state);
});
