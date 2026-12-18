"""Appelle l'API Claude et renvoie un objet JSON. Aucun contenu d'annonce n'est journalisé."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

URL_API = "https://api.anthropic.com/v1/messages"


class PlafondAtteint(Exception):
    """Le nombre maximal d'appels du passage est atteint."""


class ReponseIllisible(Exception):
    """Claude n'a pas renvoyé un objet JSON exploitable."""


def extraire_json(texte: str) -> dict:
    debut, fin = texte.find("{"), texte.rfind("}")
    if debut < 0 or fin <= debut:
        raise ReponseIllisible("aucun objet JSON")
    try:
        objet = json.loads(texte[debut : fin + 1])
    except json.JSONDecodeError as erreur:
        raise ReponseIllisible("JSON invalide") from erreur
    if not isinstance(objet, dict):
        raise ReponseIllisible("objet attendu")
    return objet


class ClientClaude:
    def __init__(self, modele: str, max_appels: int, cle_api: str | None = None, pause: float = 0.2):
        self.modele = modele
        self.max_appels = max_appels
        self.cle_api = cle_api or os.environ.get("ANTHROPIC_API_KEY", "")
        self.pause = pause
        self.appels = 0
        self.jetons_entree = 0
        self.jetons_sortie = 0
        self.jetons_cache = 0

    def _envoyer(self, systeme: str, message: str, max_jetons: int) -> str:
        corps = json.dumps({
            "model": self.modele,
            "max_tokens": max_jetons,
            # La consigne est identique d'un appel à l'autre : on demande sa mise en cache.
            "system": [{"type": "text", "text": systeme, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": message}],
        }).encode("utf-8")
        requete = urllib.request.Request(URL_API, data=corps, method="POST", headers={
            "content-type": "application/json",
            "x-api-key": self.cle_api,
            "anthropic-version": "2023-06-01",
        })
        for essai in range(4):
            try:
                with urllib.request.urlopen(requete, timeout=120) as reponse:
                    donnees = json.loads(reponse.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as erreur:
                if erreur.code in (429, 500, 502, 503, 529) and essai < 3:
                    time.sleep(5 * (essai + 1))
                    continue
                raise RuntimeError(f"API Claude : erreur HTTP {erreur.code}") from None
            except urllib.error.URLError:
                if essai < 3:
                    time.sleep(5 * (essai + 1))
                    continue
                raise RuntimeError("API Claude : connexion impossible") from None
        usage = donnees.get("usage", {})
        self.jetons_entree += usage.get("input_tokens", 0)
        self.jetons_sortie += usage.get("output_tokens", 0)
        self.jetons_entree += usage.get("cache_creation_input_tokens", 0) or 0
        self.jetons_cache += usage.get("cache_read_input_tokens", 0) or 0
        return "".join(b.get("text", "") for b in donnees.get("content", []) if b.get("type") == "text")

    def demander_json(self, systeme: str, message: str, max_jetons: int = 1200) -> dict:
        """Un appel compté ; une seconde tentative, comptée aussi, si la réponse est illisible."""
        derniere = None
        for _ in range(2):
            if self.appels >= self.max_appels:
                raise PlafondAtteint()
            self.appels += 1
            texte = self._envoyer(systeme, message, max_jetons)
            time.sleep(self.pause)
            try:
                return extraire_json(texte)
            except ReponseIllisible as erreur:
                derniere = erreur
        raise derniere
