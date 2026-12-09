"""Rutas de la cuenta de Firebase: sus atletas y su inscripción pública (tablas de la 0.13.0 en docs/BACKLOG.md). Cada
ruta usa `require_account` (`app/services/accounts.py`), no los roles del equipo.

Vacío hasta el carril de cuentas: ya está incluido en `app/main.py` para que los carriles no compartan ese archivo."""

from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/account")
