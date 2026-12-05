import assert from "node:assert/strict";
import { judgeError, judgeFix, roundPair } from "./askPlace.js";

assert.equal(judgeError({ code: 1 }), "denied");
assert.equal(judgeError({ code: 2 }), "unavailable");
assert.equal(judgeError({ code: 3 }), "timeout");
assert.equal(judgeError({}), "timeout");

const poor = judgeFix({ coords: { latitude: 9.03, longitude: 38.76, accuracy: 3001 } });
assert.equal(poor.ok, false);
assert.equal(poor.reason, "accuracy");

const fix = judgeFix({ coords: { latitude: 9.031, longitude: 38.769, accuracy: 40 } });
assert.equal(fix.ok, true);
assert.equal(fix.lat, 9.03);
assert.equal(fix.lng, 38.77);
assert.deepEqual(roundPair(8.996, 38.004), { lat: 9, lng: 38 });
