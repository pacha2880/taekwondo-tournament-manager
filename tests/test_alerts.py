import json
import logging
import threading

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main
from app.main import app
from app.services import alerts, outbox
from app.services.alerts import AlertHandler, AlertsClient, AlertsError, errors_reported_to
from app.version import __version__

URL = "https://alertas.test/alert"
KEY = "clave-secreta-777"


class AlertsServer:
    def __init__(self, status_code=200):
        self.status_code = status_code
        self.requests = []

    def handle(self, request):
        self.requests.append(request)
        return httpx.Response(self.status_code, text=f"eco de {KEY}")

    @property
    def alerts(self):
        return [json.loads(request.content) for request in self.requests]

    def client(self):
        return AlertsClient(URL, KEY, httpx.Client(transport=httpx.MockTransport(self.handle)))


@pytest.fixture()
def server(monkeypatch):
    fake = AlertsServer()
    monkeypatch.setattr(alerts, "client_from_env", fake.client)
    monkeypatch.setattr(main, "client_from_env", fake.client)
    return fake


def _raise_from_the_app():
    outbox.enqueue(None, 1, "ana@correo.test", "A", "cuerpo", None, None, True)


def _log_a_crash(logger_name="uvicorn.error"):
    try:
        _raise_from_the_app()
    except Exception as error:
        logging.getLogger(logger_name).error("Exception in ASGI application\n", exc_info=error)


def test_un_error_500_alerta_con_su_tipo_lugar_y_version_y_la_clave_va_en_la_cabecera(monkeypatch):
    monkeypatch.setenv("RENDER_GIT_COMMIT", "62e3bbe0123456789")
    server = AlertsServer()

    with errors_reported_to(server.client()) as handler:
        _log_a_crash()
        handler.wait_until_sent()

    _deploy, crash = server.alerts
    assert crash["nivel"] == "error" and crash["titulo"] == "Error 500 en la API: AttributeError"
    assert crash["detalle"].startswith("app/services/outbox.py:") and " en enqueue\n" in crash["detalle"]
    assert crash["detalle"].endswith(f"Versión {__version__} (62e3bbe)")
    assert crash["clave"].startswith("AttributeError@app/services/outbox.py:")
    assert str(server.requests[1].url) == URL and server.requests[1].headers["authorization"] == f"Bearer {KEY}"


def test_la_alerta_nunca_lleva_los_datos_del_mensaje_ni_el_texto_de_la_excepcion():
    server = AlertsServer()

    with errors_reported_to(server.client()) as handler:
        try:
            raise ValueError("Ana Perez, CI 1234567")
        except ValueError:
            logging.getLogger("app.services.x").exception("Falló el atleta %s", "Ana Perez")
        logging.getLogger("app.services.x").error("Falló el correo %s", "ana@correo.test")
        handler.wait_until_sent()

    sent = json.dumps(server.alerts, ensure_ascii=False)
    assert "Falló el atleta %s: ValueError" in sent and "Falló el correo %s" in sent
    assert not any(secret in sent for secret in ("Ana", "1234567", "ana@correo.test"))


def test_alertan_los_errores_de_la_app_y_del_servidor_pero_no_los_avisos_ni_otras_librerias():
    server = AlertsServer()

    with errors_reported_to(server.client()) as handler:
        logging.getLogger("app.services.x").warning("un aviso")
        logging.getLogger("otra.libreria").error("ajeno")
        logging.getLogger("app.services.x").error("propio")
        handler.wait_until_sent()
    logging.getLogger("app.services.x").error("después de cerrar")

    assert [alert["titulo"] for alert in server.alerts[1:]] == ["propio"]


def test_el_mismo_error_repite_la_clave_y_dos_errores_distintos_no():
    server = AlertsServer()

    with errors_reported_to(server.client()) as handler:
        _log_a_crash()
        _log_a_crash()
        logging.getLogger("app.services.x").error("otro")
        handler.wait_until_sent()

    first, second, other = [alert["clave"] for alert in server.alerts[1:]]
    assert first == second != other


def test_al_arrancar_avisa_la_version_una_vez_por_deploy_y_sin_configurar_no_manda_nada(server, _test_db):
    with TestClient(app):
        for handler in logging.getLogger("app").handlers:
            handler.wait_until_sent()

    (notice,) = server.alerts
    assert notice["nivel"] == "info" and notice["titulo"] == f"Versión {__version__} en marcha"
    assert __version__ in notice["clave"] and notice["cada_minutos"] == 43200
    assert not [h for h in logging.getLogger("app").handlers if isinstance(h, AlertHandler)]

    with errors_reported_to(None) as handler:
        assert handler is None


def test_un_servicio_de_alertas_colgado_no_frena_a_quien_registra_el_error_y_lo_que_no_entra_se_descarta():
    release = threading.Event()
    sent = []

    class Hung:
        def send(self, alert):
            release.wait(5)
            sent.append(alert)

    handler = AlertHandler(Hung())
    for n in range(alerts.MAX_WAITING_ALERTS * 3):
        handler.enqueue({"titulo": str(n)})
    assert sent == []

    release.set()
    handler.wait_until_sent()
    assert alerts.MAX_WAITING_ALERTS <= len(sent) <= alerts.MAX_WAITING_ALERTS + 1


def test_si_una_alerta_no_sale_queda_un_aviso_en_el_log_sin_la_clave_y_las_siguientes_se_intentan(caplog):
    server = AlertsServer(status_code=401)

    with caplog.at_level(logging.WARNING), errors_reported_to(server.client()) as handler:
        logging.getLogger("app.services.x").error("uno")
        handler.wait_until_sent()

    assert len(server.requests) == 2
    assert "No salió una alerta: El servicio de alertas respondió 401" in caplog.text and KEY not in caplog.text


def test_sin_red_o_con_una_direccion_mal_escrita_levanta_alerts_error_sin_la_clave():
    def no_network(request):
        raise httpx.ConnectError(f"sin red {KEY}")

    clients = [
        AlertsClient(URL, KEY, httpx.Client(transport=httpx.MockTransport(no_network))),
        AlertsClient("alertas.test/alert", KEY),
        AlertsClient("https://[mal", KEY),
        AlertsClient("http://127.0.0.1:9/alert", KEY + "\n"),
    ]
    for client in clients:
        with pytest.raises(AlertsError) as error:
            client.send({"titulo": "x"})
        assert KEY not in str(error.value)


def test_la_alerta_de_prueba_sale_y_dice_si_falta_configurar_o_si_el_servicio_la_rechaza(client, server, monkeypatch):
    url = "/api/v1/alerts/test"
    server.requests.clear()

    assert client.post(url).status_code == 204
    assert server.alerts[-1]["titulo"] == "Alerta de prueba" and "clave" not in server.alerts[-1]

    server.status_code = 401
    rejected = client.post(url)
    assert rejected.status_code == 502 and rejected.json() == {"detail": "El servicio de alertas respondió 401"}

    monkeypatch.setattr(alerts, "client_from_env", lambda: None)
    missing = client.post(url)
    assert missing.status_code == 409 and missing.json() == {"detail": "Las alertas no están configuradas en este servidor"}


def test_alerts_url_sin_clave_no_arranca_y_sin_url_no_hay_alertas(monkeypatch):
    assert alerts.client_from_env() is None

    monkeypatch.setenv("ALERTS_URL", URL)
    with pytest.raises(RuntimeError, match="ALERTS_KEY"):
        alerts.client_from_env()

    monkeypatch.setenv("ALERTS_KEY", KEY)
    assert isinstance(alerts.client_from_env(), AlertsClient)
