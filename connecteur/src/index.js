// Connecteur « Offres à impact ».
// Sert les fiches des 30 derniers jours et le référentiel, en lecture seule, sans compte ni journal.
// Aucun outil n'accepte de paramètre décrivant l'utilisateur.
// Les données sont embarquées au déploiement par le flux de production ; celles de ce dépôt
// sont des exemples fictifs.

import FICHES from "../donnees/fiches.json" with { type: "json" };
import REFERENTIEL from "../donnees/referentiel.json" with { type: "json" };

const VERSION_CONNECTEUR = "0.2.0";
const PROTOCOLE_PAR_DEFAUT = "2025-06-18";
const FICHES_PAR_PAGE = 200;
const DATE = /^\d{4}-\d{2}-\d{2}$/;

const OUTILS = [
  {
    name: "lire_referentiel",
    description:
      "Renvoie le référentiel commun : versions, définition de l'impact, listes de valeurs, pondérations.",
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
    annotations: { readOnlyHint: true },
  },
  {
    name: "lister_fiches",
    description:
      "Renvoie les fiches d'offres collectées depuis une date (AAAA-MM-JJ), les plus récentes d'abord, par pages de 200.",
    inputSchema: {
      type: "object",
      properties: {
        depuis: { type: "string", description: "Date de début, AAAA-MM-JJ. Sans date : toutes les fiches servies." },
        page: { type: "integer", minimum: 1, description: "Numéro de page, à partir de 1." },
      },
      additionalProperties: false,
    },
    annotations: { readOnlyHint: true },
  },
  {
    name: "lire_fiche",
    description: "Renvoie une fiche par son identifiant, ou signale qu'elle n'est plus servie.",
    inputSchema: {
      type: "object",
      properties: { id: { type: "string", description: "Identifiant de la fiche." } },
      required: ["id"],
      additionalProperties: false,
    },
    annotations: { readOnlyHint: true },
  },
];

const EN_TETES = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
  "Access-Control-Allow-Headers":
    "Content-Type, Accept, Authorization, Mcp-Session-Id, Mcp-Protocol-Version",
  "Cache-Control": "no-store",
};

function repondreJson(corps, statut = 200) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { ...EN_TETES, "Content-Type": "application/json; charset=utf-8" },
  });
}

function resultatOutil(donnees) {
  return { content: [{ type: "text", text: JSON.stringify(donnees) }] };
}

export function listerFiches(fiches, parametres = {}) {
  const depuis = typeof parametres.depuis === "string" && DATE.test(parametres.depuis) ? parametres.depuis : "";
  const retenues = fiches.filter((f) => (f.date_collecte || "") >= depuis);
  const pages = Math.max(1, Math.ceil(retenues.length / FICHES_PAR_PAGE));
  const page = Math.min(Math.max(1, Number.isInteger(parametres.page) ? parametres.page : 1), pages);
  const debut = (page - 1) * FICHES_PAR_PAGE;
  return { fiches: retenues.slice(debut, debut + FICHES_PAR_PAGE), page, pages, total: retenues.length };
}

function appelerOutil(nom, parametres) {
  if (nom === "lire_referentiel") return resultatOutil(REFERENTIEL);
  if (nom === "lister_fiches") return resultatOutil(listerFiches(FICHES, parametres));
  if (nom === "lire_fiche") {
    const fiche = FICHES.find((f) => f.id === parametres?.id);
    return resultatOutil(fiche ? { fiche } : { fiche: null, message: "Fiche absente : elle n'est plus servie." });
  }
  return null;
}

// Traite un message JSON-RPC ; renvoie null pour une notification (pas de réponse attendue).
export function traiterMessage(message) {
  const estRequete = message && message.id !== undefined && message.id !== null;
  const reponse = (result) => ({ jsonrpc: "2.0", id: message.id, result });
  const erreur = (code, texte) => ({
    jsonrpc: "2.0",
    id: estRequete ? message.id : null,
    error: { code, message: texte },
  });

  if (!message || message.jsonrpc !== "2.0" || typeof message.method !== "string") {
    return erreur(-32600, "Requête invalide");
  }
  if (!estRequete) return null;

  switch (message.method) {
    case "initialize":
      return reponse({
        protocolVersion: message.params?.protocolVersion || PROTOCOLE_PAR_DEFAUT,
        capabilities: { tools: {} },
        // Ce nom est proposé à l'ajout du connecteur ; l'application le désigne par ce nom exact.
        serverInfo: { name: "Offres à impact", title: "Offres à impact", version: VERSION_CONNECTEUR },
      });
    case "ping":
      return reponse({});
    case "tools/list":
      return reponse({ tools: OUTILS });
    case "tools/call": {
      const resultat = appelerOutil(message.params?.name, message.params?.arguments || {});
      if (!resultat) return erreur(-32602, "Outil inconnu");
      return reponse(resultat);
    }
    default:
      return erreur(-32601, "Méthode inconnue");
  }
}

export default {
  async fetch(requete) {
    const url = new URL(requete.url);
    if (requete.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: EN_TETES });
    }
    if (requete.method === "GET" && url.pathname === "/sante") {
      return repondreJson({
        ok: true,
        version: VERSION_CONNECTEUR,
        fiches: FICHES.length,
        referentiel: REFERENTIEL.version_referentiel,
        publication: REFERENTIEL.date_publication || null,
      });
    }
    if (requete.method !== "POST") {
      return new Response(null, { status: 405, headers: { ...EN_TETES, Allow: "POST, OPTIONS" } });
    }

    let corps;
    try {
      corps = await requete.json();
    } catch {
      return repondreJson(
        { jsonrpc: "2.0", id: null, error: { code: -32700, message: "JSON illisible" } },
        400,
      );
    }

    if (Array.isArray(corps)) {
      const reponses = corps.map(traiterMessage).filter(Boolean);
      return reponses.length
        ? repondreJson(reponses)
        : new Response(null, { status: 202, headers: EN_TETES });
    }
    const reponse = traiterMessage(corps);
    return reponse ? repondreJson(reponse) : new Response(null, { status: 202, headers: EN_TETES });
  },
};
