import assert from "node:assert/strict";
import test from "node:test";
import { inquiryApi } from "../src/api/inquiries.js";

test("inquiry update sends PATCH with If-Match revision and field edits", async (t) => {
  const originalFetch = globalThis.fetch;
  const requests = [];
  globalThis.fetch = async (url, options = {}) => {
    requests.push({
      url: String(url),
      method: options.method || "GET",
      headers: options.headers || {},
      body: options.body,
    });
    return new Response(JSON.stringify({ id: "inq-1", revision: 2 }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  };
  t.after(() => {
    globalThis.fetch = originalFetch;
  });

  await inquiryApi.update(
    "inq-1",
    {
      subject: "Updated subject",
      extracted_fields: { quantity: { value: "800 套", status: "CONFIRMED" } },
    },
    1,
  );

  assert.deepEqual(requests, [
    {
      url: "http://localhost:8010/api/v1/inquiries/inq-1",
      method: "PATCH",
      headers: { "Content-Type": "application/json", "If-Match": "1" },
      body: JSON.stringify({
        subject: "Updated subject",
        extracted_fields: { quantity: { value: "800 套", status: "CONFIRMED" } },
      }),
    },
  ]);
});
