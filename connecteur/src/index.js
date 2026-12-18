// Connecteur « Offres à impact » — version de test (étape 1 du cahier des charges).
// Sert un référentiel et deux fiches d'exemple, en lecture seule, sans compte ni journal.
// Aucun outil n'accepte de paramètre décrivant l'utilisateur.

const VERSION_CONNECTEUR = "0.1.0";
const PROTOCOLE_PAR_DEFAUT = "2025-06-18";

const REFERENTIEL = {
  version_referentiel: "0.1.0",
  version_application: "0.1.0",
  message: "Connecteur de test : les fiches servies sont des exemples fictifs.",
};

const FICHES_EXEMPLE = [
  {
    id: "exemple-1",
    exemple: true,
    intitule: "Directrice générale (exemple fictif)",
    employeur: "Association Exemple",
    secteur: "Insertion, emploi et formation",
    lieu: "Lyon",
    statut: "ouverte",
  },
  {
    id: "exemple-2",
    exemple: true,
    intitule: "Directeur des opérations (exemple fictif)",
    employeur: "Coopérative Exemple",
    secteur: "Climat et énergie",
    lieu: "Nantes",
    statut: "ouverte",
  },
];

const OUTILS = [
  {
    name: "lire_referentiel",
    description:
      "Renvoie le référentiel commun : versions, listes de valeurs et message d'information.",
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
    annotations: { readOnlyHint: true },
  },
  {
    name: "lister_fiches",
    description:
      "Renvoie les fiches d'offres publiées depuis une date (AAAA-MM-JJ, 30 jours au plus).",
    inputSchema: {
      type: "object",
      properties: {
        depuis: { type: "string", description: "Date de début, AAAA-MM-JJ." },
        page: { type: "integer", minimum: 1, description: "Numéro de page." },
      },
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

function appelerOutil(nom) {
  if (nom === "lire_referentiel") return resultatOutil(REFERENTIEL);
  if (nom === "lister_fiches") {
    return resultatOutil({ fiches: FICHES_EXEMPLE, page: 1, pages: 1 });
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
      const resultat = appelerOutil(message.params?.name);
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
      return repondreJson({ ok: true, version: VERSION_CONNECTEUR });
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
