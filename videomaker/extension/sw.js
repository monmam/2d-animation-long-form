// Clicking the toolbar icon opens (or focuses) the app tab. All logic lives in app.js so it can show UI.
const APP = chrome.runtime.getURL("app.html");
chrome.action.onClicked.addListener(async () => {
  const [t] = await chrome.tabs.query({ url: APP });
  if (t) { await chrome.tabs.update(t.id, { active: true }); await chrome.windows.update(t.windowId, { focused: true }); }
  else await chrome.tabs.create({ url: APP });
});
