import test from "node:test";
import assert from "node:assert/strict";
import { assistantResponseSelector, providerDetails } from "./providers.mjs";

test("provider selection maps Claude and ChatGPT to their signed-in web apps", () => {
  assert.deepEqual(providerDetails("claude"), {
    label: "Claude",
    url: "https://claude.ai/new?incognito",
    match: "https://claude.ai/*",
  });
  assert.deepEqual(providerDetails("chatgpt"), {
    label: "ChatGPT",
    url: "https://chatgpt.com/?temporary-chat=true",
    match: "https://chatgpt.com/*",
    freshTab: true,
    temporary: true,
  });
});

test("ChatGPT requests use an isolated tab and require Temporary Chat", () => {
  assert.equal(providerDetails("chatgpt").freshTab, true);
  assert.equal(providerDetails("chatgpt").temporary, true);
  assert.equal(providerDetails("claude").temporary, undefined);
});

test("ChatGPT response reader follows the current conversation DOM", () => {
  assert.equal(assistantResponseSelector("chatgpt"), '[data-chatgpt-search-unit-key$=":assistant"] [data-response-body], [data-message-author-role="assistant"]');
});

test("an unknown provider safely falls back to Claude", () => {
  assert.deepEqual(providerDetails("other"), providerDetails("claude"));
});
