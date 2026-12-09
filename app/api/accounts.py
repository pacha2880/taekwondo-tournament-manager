"""El admin y las cuentas: listarlas, desactivarlas y vincular un atleta a una (tablas de la 0.13.0 en docs/BACKLOG.md).

Vacío hasta el carril de cuentas: ya está incluido en `app/main.py` para que los carriles no compartan ese archivo."""

from fastapi import APIRouter

from app.auth import ADMIN_ONLY

router = APIRouter(prefix="/api/v1", dependencies=ADMIN_ONLY)
