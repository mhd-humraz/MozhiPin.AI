export const chooseZone =
  Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
export const zones = Array.from(
  new Set([
    "UTC",
    "Asia/Kolkata",
    chooseZone,
    ...Intl.supportedValuesOf("timeZone"),
  ]),
).sort();
