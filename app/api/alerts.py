from fastapi import APIRouter

from app.api_docs import TAG_SYSTEM, errors
from app.auth import ADMIN_ONLY
from app.services import alerts

router = APIRouter(prefix="/api/v1/alerts", tags=[TAG_SYSTEM], dependencies=ADMIN_ONLY)


@router.post(
    "/test",
    status_code=204,
    summary="Mandar una alerta de prueba",
    description="Manda un aviso al canal de alertas de quien mantiene el servidor, para comprobar que llega. No toca ningún "
    "torneo. Solo admin.",
    responses=errors(
        {
            409: "El servidor no tiene alertas configuradas.",
            502: "El servicio de alertas no respondió o rechazó la clave.",
        },
        auth=True,
    ),
)
def send_test_alert():
    alerts.send_test_alert()
