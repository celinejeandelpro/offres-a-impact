import test from "node:test";
import assert from "node:assert/strict";
import worker, { traiterMessage } from "../src/index.js";

const appeler = (corps, methode = "POST") =>
  worker.fetch(
    new Request("https://exemple.test/", {
      method: methode,
      headers: { "Content-Type": "application/json" },
      body: methode === "POST" ? JSON.stringify(corps) : undefined,
    }),
  );

test("initialize reprend la version de protocole demandée", async () => {
  const r = await (await appeler({ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2025-03-26" } })).json();
  assert.equal(r.result.protocolVersion, "2025-03-26");
  assert.deepEqual(r.result.capabilities, { tools: {} });
});

test("une notification ne reçoit pas de réponse", async () => {
  const r = await appeler({ jsonrpc: "2.0", method: "notifications/initialized" });
  assert.equal(r.status, 202);
});

test("aucun outil n'accepte de paramètre décrivant l'utilisateur", () => {
  const { tools } = traiterMessage({ jsonrpc: "2.0", id: 2, method: "tools/list" }).result;
  const parametres = tools.flatMap((o) => Object.keys(o.inputSchema.properties));
  assert.deepEqual(parametres.sort(), ["depuis", "page"]);
});

test("lister_fiches renvoie des fiches d'exemple", async () => {
  const r = await (await appeler({ jsonrpc: "2.0", id: 3, method: "tools/call", params: { name: "lister_fiches", arguments: {} } })).json();
  const donnees = JSON.parse(r.result.content[0].text);
  assert.equal(donnees.fiches.length, 2);
  assert.ok(donnees.fiches.every((f) => f.exemple === true));
});

test("outil inconnu et méthode GET sont refusés", async () => {
  const r = await (await appeler({ jsonrpc: "2.0", id: 4, method: "tools/call", params: { name: "autre" } })).json();
  assert.equal(r.error.code, -32602);
  assert.equal((await appeler(null, "GET")).status, 405);
});
