import contextlib
import logging
import queue
import threading
import traceback
from pathlib import Path

import httpx
from fastapi import HTTPException

from app import config
from app.version import __version__

SEND_TIMEOUT_SECONDS = 10
SECONDS_TO_FINISH_AT_SHUTDOWN = 3
MAX_WAITING_ALERTS = 50
MAX_TITLE_LENGTH = 200
MINUTES_BETWEEN_NOTICES_OF_THE_SAME_DEPLOY = 30 * 24 * 60
LOGGERS_WHOSE_ERRORS_ALERT = ("app", "uvicorn.error")
CLEARER_TITLES = {"Exception in ASGI application": "Error 500 en la API"}
PROJECT_FOLDER = Path(__file__).resolve().parents[2]

logger = logging.getLogger(__name__)


class AlertsError(Exception):
    pass


class AlertsClient:
    def __init__(self, url: str, key: str, client: httpx.Client | None = None):
        self._url = url
        self._key = key
        self._client = client or httpx.Client(timeout=SEND_TIMEOUT_SECONDS)

    def send(self, alert: dict) -> None:
        try:
            response = self._client.post(self._url, headers={"Authorization": f"Bearer {self._key}"}, json=alert)
        except (httpx.HTTPError, httpx.InvalidURL, UnicodeEncodeError) as error:
            raise AlertsError(f"No se pudo contactar al servicio de alertas ({type(error).__name__})") from error
        if not response.is_success:
            raise AlertsError(f"El servicio de alertas respondió {response.status_code}")


def client_from_env() -> AlertsClient | None:
    url = config.alerts_url()
    if url is None:
        return None
    key = config.alerts_key()
    if key is None:
        raise RuntimeError("ALERTS_URL requiere configurar ALERTS_KEY")
    return AlertsClient(url, key)


def running_version() -> str:
    commit = config.deployed_commit()
    return f"{__version__} ({commit[:7]})" if commit else __version__


def alert_from(record: logging.LogRecord) -> dict:
    template_without_its_data = str(record.msg).strip().split("\n")[0]
    what_failed = CLEARER_TITLES.get(template_without_its_data, template_without_its_data)
    error = record.exc_info[1] if record.exc_info else None
    title = f"{what_failed}: {type(error).__name__}" if error else what_failed
    route_with_an_invalid_response = getattr(error, "endpoint_path", None)
    place = _last_line_of_the_app(error) or route_with_an_invalid_response or f"{record.name}:{record.lineno}"
    return {
        "nivel": "error",
        "titulo": title[:MAX_TITLE_LENGTH] or record.name,
        "detalle": f"{place}\nVersión {running_version()}",
        "clave": f"{type(error).__name__}@{place}"[:MAX_TITLE_LENGTH],
    }


def _last_line_of_the_app(error: BaseException | None) -> str | None:
    if error is None:
        return None
    for frame in reversed(traceback.extract_tb(error.__traceback__)):
        path = Path(frame.filename)
        if path.is_relative_to(PROJECT_FOLDER / "app"):
            return f"{path.relative_to(PROJECT_FOLDER).as_posix()}:{frame.lineno} en {frame.name}"
    return None


def deploy_notice() -> dict:
    return {
        "nivel": "info",
        "titulo": f"Versión {running_version()} en marcha",
        "clave": f"en marcha {running_version()}",
        "cada_minutos": MINUTES_BETWEEN_NOTICES_OF_THE_SAME_DEPLOY,
    }


class AlertHandler(logging.Handler):
    def __init__(self, client: AlertsClient):
        super().__init__(level=logging.ERROR)
        self._client = client
        self._waiting: queue.Queue[dict | None] = queue.Queue(maxsize=MAX_WAITING_ALERTS)
        self._sender = threading.Thread(target=self._send_until_told_to_finish, name="alerts", daemon=True)
        self._sender.start()

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.enqueue(alert_from(record))
        except Exception:
            self.handleError(record)

    def enqueue(self, alert: dict) -> None:
        with contextlib.suppress(queue.Full):
            self._waiting.put_nowait(alert)

    def wait_until_sent(self) -> None:
        self._waiting.join()

    def finish_sending(self) -> None:
        with contextlib.suppress(queue.Full):
            self._waiting.put_nowait(None)
        self._sender.join(SECONDS_TO_FINISH_AT_SHUTDOWN)

    def _send_until_told_to_finish(self) -> None:
        while (alert := self._waiting.get()) is not None:
            try:
                self._client.send(alert)
            except Exception as error:
                logger.warning("No salió una alerta: %s", error)
            finally:
                self._waiting.task_done()


@contextlib.contextmanager
def errors_reported_to(client: AlertsClient | None):
    if client is None:
        yield None
        return
    handler = AlertHandler(client)
    handler.enqueue(deploy_notice())
    loggers = [logging.getLogger(name) for name in LOGGERS_WHOSE_ERRORS_ALERT]
    for each in loggers:
        each.addHandler(handler)
    try:
        yield handler
    finally:
        for each in loggers:
            each.removeHandler(handler)
        handler.finish_sending()


def send_test_alert() -> None:
    client = client_from_env()
    if client is None:
        raise HTTPException(409, "Las alertas no están configuradas en este servidor")
    try:
        client.send({"nivel": "info", "titulo": "Alerta de prueba", "detalle": f"Versión {running_version()}"})
    except AlertsError as error:
        raise HTTPException(502, str(error)) from error
