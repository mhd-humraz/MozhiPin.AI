import assert from "node:assert/strict";
import test from "node:test";
import {
  clearLogin,
  currentLogin,
  extendLogin,
  storeLogin,
} from "../src/api/session";

let login;
globalThis.chrome = {
  storage: {
    session: {
      get: async () => ({ login }),
      set: async (data) => {
        login = data.login;
      },
      remove: async () => {
        login = undefined;
      },
    },
  },
};
const entry = (token, minutes = 1, owner = "owner") => ({
  token,
  expires_at: new Date(Date.now() + minutes * 60000).toISOString(),
  account: { id: owner, username: owner, retention_days: 30 },
});

test("late expiration or 401 cannot clear a different account's login", async () => {
  login = entry("new", 65, "other");
  assert.equal(await clearLogin("old"), false);
  assert.equal((await currentLogin()).token, "new");
  assert.equal(await extendLogin(entry("old", 65)), false);
  assert.equal((await currentLogin()).account.id, "other");
});

test("recording grant survives the old expiry timer; logout still clears it", async () => {
  login = entry("token", 1);
  assert.equal(await extendLogin(entry("token", 65)), true);
  assert.equal(await clearLogin("token", true), false);
  assert.equal(await clearLogin("token"), true);
  assert.equal(await currentLogin(), undefined);
});

test("simultaneous sign-ins cannot overwrite each other", async () => {
  login = undefined;
  const results = await Promise.all([
    storeLogin(entry("a")),
    storeLogin(entry("b", 1, "other")),
  ]);
  assert.deepEqual(results.sort(), [false, true]);
  assert.ok(["a", "b"].includes((await currentLogin()).token));
});

test("malformed legacy session is treated as signed out without dereferencing owner", async () => {
  login = {
    token: "legacy",
    expires_at: new Date(Date.now() + 60000).toISOString(),
  };
  assert.equal(await currentLogin(), undefined);
  assert.equal(await storeLogin(entry("replacement")), true);
  assert.equal((await currentLogin()).account.id, "owner");
});
