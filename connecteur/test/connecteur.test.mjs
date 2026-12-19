import test from "node:test";
import assert from "node:assert/strict";
import worker, { traiterMessage, listerFiches } from "../src/index.js";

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
  assert.deepEqual(parametres.sort(), ["depuis", "id", "page"]);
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

test("lister_fiches filtre par date et découpe en pages de 200", () => {
  const fiches = Array.from({ length: 450 }, (_, i) => ({ id: String(i), date_collecte: i < 300 ? "2026-12-10" : "2026-12-01" }));
  const tout = listerFiches(fiches, {});
  assert.deepEqual([tout.fiches.length, tout.pages, tout.total], [200, 3, 450]);
  assert.equal(listerFiches(fiches, { page: 3 }).fiches.length, 50);
  assert.equal(listerFiches(fiches, { depuis: "2026-12-05" }).total, 300);
  assert.equal(listerFiches(fiches, { depuis: "n'importe quoi", page: 99 }).page, 3);
});

test("lire_fiche renvoie la fiche ou signale son absence", async () => {
  const appel = (id) => appeler({ jsonrpc: "2.0", id: 5, method: "tools/call", params: { name: "lire_fiche", arguments: { id } } }).then((r) => r.json()).then((r) => JSON.parse(r.result.content[0].text));
  assert.equal((await appel("exemple-1")).fiche.id, "exemple-1");
  assert.equal((await appel("inconnue")).fiche, null);
});
