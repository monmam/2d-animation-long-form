export const PROVIDERS = Object.freeze({
  claude: Object.freeze({
    label: "Claude",
    url: "https://claude.ai/new?incognito",
    match: "https://claude.ai/*",
  }),
  chatgpt: Object.freeze({
    label: "ChatGPT",
    url: "https://chatgpt.com/?temporary-chat=true",
    match: "https://chatgpt.com/*",
    freshTab: true,
    temporary: true,
  }),
});

export function providerDetails(name) {
  return PROVIDERS[name] || PROVIDERS.claude;
}

export function assistantResponseSelector(name) {
  return name === "chatgpt"
    ? '[data-chatgpt-search-unit-key$=":assistant"] [data-response-body], [data-message-author-role="assistant"]'
    : '[data-is-streaming], .font-claude-response, [class*="font-claude-message"]';
}
