// The worker keeps no recording state or credentials.
chrome.runtime.onMessage.addListener((message, sender, respond) => {
  if (
    sender.id !== chrome.runtime.id ||
    !["dashboard", "import", "settings"].includes(message?.page)
  )
    return;
  chrome.tabs
    .create({ url: chrome.runtime.getURL("workspace.html#" + message.page) })
    .then(
      () => respond(true),
      () => respond(false),
    );
  return true;
});
