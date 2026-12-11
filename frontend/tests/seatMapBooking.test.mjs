import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { after, before, test } from "node:test";
import { URL } from "node:url";
import { createServer } from "vite";

const sample = JSON.parse(
  await readFile(
    new URL(
      "../../docs/contracts/samples/booking-create.ok.json",
      import.meta.url,
    ),
    "utf8",
  ),
);
const now = Date.parse("2026-12-04T00:00:00+08:00");
let server;
let submitBooking;
let SeatMapSession;
let ApiError;

before(async () => {
  server = await createServer({ server: { middlewareMode: true, ws: false } });
  ({ submitBooking } = await server.ssrLoadModule(
    "/src/common/api/seatMap.ts",
  ));
  ({ SeatMapSession } = await server.ssrLoadModule(
    "/src/common/api/seatMapSession.ts",
  ));
  ({ ApiError } = await server.ssrLoadModule("/src/common/api/types.ts"));
});

after(async () => {
  await server?.close();
});

test("submits one POST and accepts distinct single-seat receipts in any order", async (context) => {
  const [first, second] = sample.payload.items;
  const request = context.mock.method(
    globalThis,
    "fetch",
    async (url, options) => {
      assert.equal(url, "/api/bookings");
      assert.equal(options.method, "POST");
      assert.deepEqual(JSON.parse(options.body), {
        eventId: 2,
        seatIds: [1, 2],
      });
      return globalThis.Response.json({
        ...sample,
        payload: { items: [second, first] },
      });
    },
  );

  assert.deepEqual(await submitBooking(2, [1, 2]), [second, first]);
  assert.equal(request.mock.callCount(), 1);
});

test("treats malformed or partial booking receipts as an unconfirmed submission", async (context) => {
  const [first, second] = sample.payload.items;
  const invalid = [
    first,
    null,
    { items: [] },
    { items: [first] },
    { items: [first, { ...second, id: first.id }] },
    { items: [first, { ...second, ticketCode: first.ticketCode }] },
    { items: [first, { ...second, ticketCode: "INVALID" }] },
    { items: [first, { ...second, event: { ...second.event, id: 3 } }] },
    { items: [first, { ...second, seats: first.seats }] },
    { items: [first, { ...second, seats: [...first.seats, ...second.seats] }] },
    { items: [first, { ...second, seats: [{ ...second.seats[0], id: 3 }] }] },
  ];
  for (const payload of invalid) {
    const request = context.mock.method(globalThis, "fetch", async () =>
      globalThis.Response.json({ ...sample, payload }),
    );
    await assert.rejects(submitBooking(2, [1, 2]), /我的预约/);
    assert.equal(request.mock.callCount(), 1);
    request.mock.restore();
  }
});

function seatMap(eventId, statuses = ["available", "available"]) {
  const [first] = sample.payload.items;
  const seats = sample.payload.items.map((item) => item.seats[0]);
  return {
    event: { ...first.event, id: eventId },
    seats,
    seatStates: new Map(seats.map((seat, index) => [seat.id, statuses[index]])),
  };
}

function deferred() {
  let resolve;
  const promise = new Promise((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

test("a second confirmation cannot reuse a pending or completed receipt", async () => {
  const reply = deferred();
  let submissions = 0;
  const session = new SeatMapSession({
    loadSeatMap: async (eventId) => seatMap(eventId),
    submitBooking: () => {
      submissions += 1;
      return reply.promise;
    },
  });
  await session.open(2);
  session.toggle(1, now);
  session.toggle(2, now);

  const confirmation = session.confirm(now);
  assert.equal(await session.confirm(now), null);
  reply.resolve(sample.payload.items);
  assert.deepEqual(await confirmation, { completed: sample.payload.items });
  assert.equal(await session.confirm(now), null);
  assert.equal(submissions, 1);
  assert.equal(session.state.selected.size, 0);
});

test("a receipt is ignored when an activity changes during the post-submit refresh", async () => {
  const refresh = deferred();
  const refreshing = deferred();
  let loadCount = 0;
  const session = new SeatMapSession({
    loadSeatMap: async (eventId) => {
      loadCount += 1;
      if (loadCount === 2) {
        refreshing.resolve();
        return refresh.promise;
      }
      return seatMap(eventId);
    },
    submitBooking: async () => [sample.payload.items[0]],
  });
  await session.open(2);
  session.toggle(1, now);
  const confirmation = session.confirm(now);
  await refreshing.promise;
  await session.open(3);
  refresh.resolve(seatMap(2, ["sold", "available"]));

  assert.equal(await confirmation, null);
  assert.equal(session.state.data.event.id, 3);
  assert.equal(session.state.completed, null);
});

test("a booking conflict refreshes the map and preserves only valid choices", async () => {
  let statuses = ["available", "available"];
  const session = new SeatMapSession({
    loadSeatMap: async (eventId) => seatMap(eventId, statuses),
    submitBooking: async () => {
      statuses = ["sold", "available"];
      throw new ApiError(409, "座位已被预约");
    },
  });
  await session.open(2);
  session.toggle(1, now);
  session.toggle(2, now);

  assert.match((await session.confirm(now)).notice, /座位已被预约/);
  assert.deepEqual([...session.state.selected], [2]);
  assert.equal(session.state.completed, null);
});

test("a conflict and a failed follow-up refresh share one notice", async () => {
  let loads = 0;
  const session = new SeatMapSession({
    loadSeatMap: async (eventId) => {
      loads += 1;
      if (loads > 1) {
        throw new Error("库存查询失败");
      }
      return seatMap(eventId);
    },
    submitBooking: async () => {
      throw new ApiError(409, "座位已被预约");
    },
  });
  await session.open(2);
  session.toggle(1, now);

  assert.match(
    (await session.confirm(now)).notice,
    /座位已被预约.*库存查询失败/,
  );
  assert.equal(session.state.refreshError.notify, false);
  assert.match(session.disabledReason(now), /座位状态更新失败/);
});

test("a successful booking carries a warning when the seat map cannot refresh", async () => {
  let loads = 0;
  const completed = [sample.payload.items[0]];
  const session = new SeatMapSession({
    loadSeatMap: async (eventId) => {
      loads += 1;
      if (loads > 1) {
        throw new Error("库存查询失败");
      }
      return seatMap(eventId);
    },
    submitBooking: async () => completed,
  });
  await session.open(2);
  session.toggle(1, now);

  assert.deepEqual(await session.confirm(now), {
    completed,
    refreshWarning: "库存查询失败",
  });
  assert.equal(session.state.refreshError.notify, false);
});

test("a transport failure asks for verification without retrying the POST", async () => {
  let submissions = 0;
  const session = new SeatMapSession({
    loadSeatMap: async (eventId) => seatMap(eventId),
    submitBooking: async () => {
      submissions += 1;
      throw new ApiError(0, "网络错误");
    },
  });
  await session.open(2);
  session.toggle(1, now);

  assert.match((await session.confirm(now)).notice, /我的预约/);
  assert.equal(submissions, 1);
});
