"""Lecture de l'heure courante."""

from datetime import datetime, timezone


def now_utc() -> datetime:
    """Heure courante en UTC : même résultat sur GitHub Actions et en local."""
    return datetime.now(timezone.utc)
