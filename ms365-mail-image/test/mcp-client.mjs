// Run inside the container by test.sh: node - <api key> < mcp-client.mjs
// Prints what the bridge answers, one `name=value` line each: the health check, a call with no key, a
// call with a wrong key, and the names of the tools a session lists, sorted.
const key = process.argv[2];
const base = "http://127.0.0.1:8000";
const headers = { "Content-Type": "application/json", Accept: "application/json, text/event-stream" };
const rpc = (id, method, params = {}) => JSON.stringify({ jsonrpc: "2.0", id, method, params });

// A Streamable HTTP answer is JSON or one server-sent event.
const parse = async (response) => {
  const text = await response.text();
  const data = text.startsWith("event:") ? text.split("\n").find((line) => line.startsWith("data:")).slice(5) : text;
  return JSON.parse(data);
};

const health = await fetch(`${base}/healthz`);
console.log(`health=${health.status}`);

const initialize = rpc(1, "initialize", {
  protocolVersion: "2025-03-26",
  capabilities: {},
  clientInfo: { name: "hub-ms365-mail-test", version: "0" },
});
const noKey = await fetch(`${base}/mcp`, { method: "POST", headers, body: initialize });
console.log(`no_key=${noKey.status}`);
const wrongKey = await fetch(`${base}/mcp`, { method: "POST", headers: { ...headers, "X-Api-Key": "wrong" }, body: initialize });
console.log(`wrong_key=${wrongKey.status}`);

const auth = { ...headers, "X-Api-Key": key };
const opened = await fetch(`${base}/mcp`, { method: "POST", headers: auth, body: initialize });
const session = { ...auth, "Mcp-Session-Id": opened.headers.get("mcp-session-id") };
await fetch(`${base}/mcp`, { method: "POST", headers: session, body: JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }) });
const listed = await parse(await fetch(`${base}/mcp`, { method: "POST", headers: session, body: rpc(2, "tools/list") }));
console.log(`tools=${listed.result.tools.map((tool) => tool.name).sort().join(",")}`);
process.exit(0);
