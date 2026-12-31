import { Recorder } from "./recorder";
let current: Recorder | undefined;
async function command(message: any) {
  if (message.op === "status") return current?.status() ?? null;
  if (message.op === "start") {
    if (current) throw Error("Already recording");
    current = new Recorder(
      message.data,
      () => {
        current = undefined;
        void chrome.runtime
          .sendMessage({ target: "worker", op: "ended" })
          .catch(() => {});
      },
      message.loginMarker,
    );
    try {
      await current.start(message.streamId, message.expires);
    } catch (e) {
      current = undefined;
      throw e;
    }
    return current.status();
  }
  if (current?.data.id === message.id)
    await current?.stop(message.reason, message.op === "discard");
  return null;
}
chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (sender.id !== chrome.runtime.id || message.target !== "offscreen") return;
  command(message).then(
    (data) => reply({ data }),
    () =>
      reply({
        error:
          "Capture could not start. Check Chrome tab permissions, free storage or import a file.",
      }),
  );
  return true;
});
