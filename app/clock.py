"""Reloj del servidor. Todo `now` pasa por acá para que los tests lo controlen con el fixture `clock`."""

from datetime import datetime, timezone


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_naive() -> datetime:
    """Hora del servidor en UTC sin zona, como se guardan todas las columnas `DateTime`."""
    return utc_now().replace(tzinfo=None)
