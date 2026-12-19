// Notation par code des offres : filtres éliminatoires puis score de 0 à 100.
// Fonctions pures, sans accès au réseau ni à la page, pour pouvoir être vérifiées à part.

export const CRITERES_VIDES = {
  mots_cles: [],            // mots ou expressions cherchés dans l'intitulé
  familles: [],             // familles de poste souhaitées ; vide : pas de préférence
  niveaux: [],              // niveaux acceptés ; vide : tous
  secteurs: {},             // code de secteur → "prioritaire" | "ecarte" ; absent : accepté
  types_structure: [],      // types souhaités ; vide : pas de préférence
  regions: [],              // régions acceptées ; vide : partout
  lieux: [],                // villes ou départements acceptés, en plus des régions
  teletravail_total: false, // inclure les offres en télétravail complet
  salaire_plancher: null,   // en euros bruts par an
  contrats: [],             // contrats acceptés ; vide : tous
  preferences: "",          // texte libre, lu plus tard par Claude
};

export function sansAccents(texte) {
  return String(texte ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
    .replace(/[^a-z0-9]+/g, " ").trim();
}

const NON_PRECISE = new Set(["", "non-precise", "autre"]);
const connu = (valeur) => valeur != null && !NON_PRECISE.has(String(valeur));

// Salaire annuel en euros, ou null quand la fiche ne permet pas de le comparer.
export function salaireAnnuel(salaire) {
  if (!salaire || (salaire.devise && salaire.devise !== "EUR")) return null;
  const facteur = { annuel: 1, mensuel: 12 }[salaire.periode || "annuel"];
  if (!facteur) return null;
  const min = Number(salaire.min) || null, max = Number(salaire.max) || null;
  if (!min && !max) return null;
  return { min: (min || max) * facteur, max: (max || min) * facteur };
}

// "oui", "non" ou "inconnu" : le lieu de la fiche est-il dans les zones choisies ?
export function lieuDansZones(lieu, criteres) {
  const zones = [...(criteres.regions || []), ...(criteres.lieux || [])].map(sansAccents).filter(Boolean);
  if (!zones.length) return "oui";
  const champs = [lieu?.ville, lieu?.departement, lieu?.region].map(sansAccents).filter(Boolean);
  if (!champs.length) {
    const pays = sansAccents(lieu?.pays);
    return pays && pays !== "france" ? "non" : "inconnu";
  }
  return champs.some((champ) => zones.includes(champ)) ? "oui" : "non";
}

const MOTS_VIDES = new Set(["de", "des", "du", "la", "le", "les", "l", "d", "et", "en", "a", "au", "aux", "of", "the", "and", "for", "h", "f"]);
// Mots utiles d'un texte, ramenés à une forme commune : sans accents, sans pluriel, masculin et féminin réunis
// (« directrice » et « directeur », « générale » et « général », « déléguée » et « délégué »).
export function racines(texte) {
  return sansAccents(texte).split(" ").filter((mot) => mot && !MOTS_VIDES.has(mot)).map((mot) => {
    if (mot.length <= 3) return mot;
    let racine = mot.replace(/s$/, "").replace(/rice$/, "eur").replace(/iere$/, "ier").replace(/e+$/, "");
    return racine.length >= 3 ? racine : mot;
  });
}

// Mots-clés trouvés dans l'intitulé : tous les mots du mot-clé y figurent, dans n'importe quel ordre.
function motsCles(intitule, mots) {
  const titre = new Set(racines(intitule));
  return (mots || []).filter((mot) => { const r = racines(mot); return r.length > 0 && r.every((x) => titre.has(x)); });
}

// Renvoie { elimine, motifs, score, detail, evaluation }.
export function noter(fiche, criteres, referentiel) {
  const c = { ...CRITERES_VIDES, ...(criteres || {}) };
  const poids = { famille_poste: 30, secteur_prioritaire: 20, mots_cles_intitule: 15, lieu_teletravail: 15, salaire: 10, structure: 10, ...(referentiel?.ponderations || {}) };
  const seuils = { interessante: 70, compatible: 40, ...(referentiel?.seuils || {}) };
  const motifs = [];
  const total = fiche.teletravail === "total";
  const zone = lieuDansZones(fiche.lieu, c);
  const salaire = salaireAnnuel(fiche.salaire);

  // Filtres éliminatoires.
  if (c.secteurs?.[fiche.secteur] === "ecarte") motifs.push("Secteur que vous avez écarté");
  if (c.niveaux.length && connu(fiche.niveau) && !c.niveaux.includes(fiche.niveau)) motifs.push("Niveau de poste non souhaité");
  if (c.contrats.length && connu(fiche.contrat) && !c.contrats.includes(fiche.contrat)) motifs.push("Type de contrat non souhaité");
  if (total && !c.teletravail_total) motifs.push("Télétravail complet, que vous n'avez pas demandé");
  if (total && c.teletravail_total && fiche.teletravail_france === "exclu") motifs.push("Télétravail non ouvert depuis la France");
  if (!total && zone === "non") motifs.push("Lieu hors de vos zones");
  if (c.salaire_plancher && salaire && salaire.max < c.salaire_plancher) motifs.push("Salaire maximal sous votre plancher");

  // Score : un critère que la fiche ne renseigne pas, ou que vous n'avez pas réglé, compte pour moitié.
  const detail = [];
  const ajouter = (cle, libelle, part, raison) => detail.push({ cle, libelle, points: Math.round(poids[cle] * part * 10) / 10, sur: poids[cle], raison });

  if (!c.familles.length) ajouter("famille_poste", "Famille de poste", 0.5, "aucune famille choisie");
  else if (!connu(fiche.famille_poste)) ajouter("famille_poste", "Famille de poste", 0.5, "non précisée dans la fiche");
  else ajouter("famille_poste", "Famille de poste", c.familles.includes(fiche.famille_poste) ? 1 : 0, c.familles.includes(fiche.famille_poste) ? "famille souhaitée" : "autre famille");

  const prioritaires = Object.values(c.secteurs || {}).filter((v) => v === "prioritaire").length;
  const rangs = [fiche.secteur, fiche.secteur_secondaire].map((s) => c.secteurs?.[s]);
  if (!prioritaires) ajouter("secteur_prioritaire", "Secteur", 0.5, "aucun secteur prioritaire choisi");
  else if (rangs[0] === "prioritaire") ajouter("secteur_prioritaire", "Secteur", 1, "secteur prioritaire");
  else if (rangs[1] === "prioritaire") ajouter("secteur_prioritaire", "Secteur", 0.5, "secteur secondaire prioritaire");
  else ajouter("secteur_prioritaire", "Secteur", 0, "secteur accepté, non prioritaire");

  const trouves = motsCles(fiche.intitule, c.mots_cles);
  if (!c.mots_cles.length) ajouter("mots_cles_intitule", "Mots-clés dans l'intitulé", 0.5, "aucun mot-clé saisi");
  else ajouter("mots_cles_intitule", "Mots-clés dans l'intitulé", trouves.length ? 1 : 0, trouves.length ? "trouvé : " + trouves.join(", ") : "aucun de vos mots-clés");

  const zonesChoisies = (c.regions.length + c.lieux.length) > 0;
  if (total) ajouter("lieu_teletravail", "Lieu et télétravail", c.teletravail_total ? 1 : 0, "télétravail complet");
  else if (!zonesChoisies) ajouter("lieu_teletravail", "Lieu et télétravail", 0.5, "aucune zone choisie");
  else if (zone === "oui") ajouter("lieu_teletravail", "Lieu et télétravail", 1, "dans vos zones");
  else if (zone === "inconnu") ajouter("lieu_teletravail", "Lieu et télétravail", 0.5, "lieu non précisé");
  else ajouter("lieu_teletravail", "Lieu et télétravail", 0, "hors de vos zones");

  if (!c.salaire_plancher) ajouter("salaire", "Salaire", 0.5, "aucun plancher saisi");
  else if (!salaire) ajouter("salaire", "Salaire", 0.5, fiche.salaire ? "salaire non comparable (devise ou période)" : "non précisé dans la fiche");
  else if (salaire.min >= c.salaire_plancher) ajouter("salaire", "Salaire", 1, "au-dessus de votre plancher");
  else if (salaire.max >= c.salaire_plancher) ajouter("salaire", "Salaire", 0.5, "fourchette à cheval sur votre plancher");
  else ajouter("salaire", "Salaire", 0, "sous votre plancher");

  if (!c.types_structure.length) ajouter("structure", "Type de structure", 0.5, "aucun type choisi");
  else if (!connu(fiche.type_structure)) ajouter("structure", "Type de structure", 0.5, "non précisé dans la fiche");
  else ajouter("structure", "Type de structure", c.types_structure.includes(fiche.type_structure) ? 1 : 0, c.types_structure.includes(fiche.type_structure) ? "type souhaité" : "autre type");

  const score = Math.round(detail.reduce((somme, d) => somme + d.points, 0));
  const elimine = motifs.length > 0;
  const evaluation = elimine ? "non-pertinente" : score >= seuils.interessante ? "interessante" : score >= seuils.compatible ? "compatible" : "non-pertinente";
  return { elimine, motifs, score, detail, evaluation };
}

// Les critères ont-ils été réglés ? Sert à l'écran de démarrage.
export function criteresRenseignes(criteres) {
  const c = { ...CRITERES_VIDES, ...(criteres || {}) };
  return Boolean(c.mots_cles.length || c.familles.length || c.regions.length || c.lieux.length ||
    c.types_structure.length || c.salaire_plancher || Object.keys(c.secteurs || {}).length);
}
