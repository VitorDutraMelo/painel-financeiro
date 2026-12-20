"""Ciclo de sincronização: lê da IQ Option e envia ao painel."""
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from . import normalize
from .broker import (
    INSTRUMENTS,
    Broker,
    BrokerError,
    NoRealAccount,
    RequestRefused,
    SessionExpired,
    UnexpectedFormat,
)
from .panel import Panel, PanelError, Revoked

HEARTBEAT = 30
SYNC_EVERY = 60
BATCH = 200


def synchronize(broker: Broker, panel: Panel, since: str | None, names: dict[int, str],
                log: Callable[[str], None]) -> tuple[int, int]:
    """Uma sincronização completa. Retorna (operações novas, registros recusados)."""
    started = datetime.now(UTC)
    limit = datetime.fromisoformat(since) if since else None
    acc = broker.real_account()
    balance_id = str(acc["id"])
    account = {"balance_type": acc["type"], "balance_id": balance_id, "currency": acc["currency"],
               "available": str(acc["amount"])}
    new = rejected = answered = 0
    batch: list[dict] = []

    def flush(**extra):
        nonlocal new, batch
        new += panel.sync({"account": account, "started_at": started.isoformat(),
                           "trades": batch, **extra})["new"]
        batch = []

    skipped = []
    for instrument in INSTRUMENTS:
        seen = bad = 0
        try:
            for rows in broker.history(int(balance_id), instrument):
                newest = None
                for p in rows:
                    seen += 1
                    try:
                        row = normalize.position(p, instrument, balance_id, names, is_open=False)
                    except normalize.Rejected:
                        bad += 1
                        continue
                    closed = datetime.fromisoformat(row["closed_at"])
                    newest = max(newest or closed, closed)
                    if not limit or closed >= limit:
                        batch.append(row)
                    if len(batch) >= BATCH:
                        flush()
                if limit and newest and newest < limit:
                    break  # a página inteira é mais antiga que a última sincronização
            answered += 1
        except RequestRefused:
            skipped.append(instrument)
            continue
        if seen and bad == seen:
            raise UnexpectedFormat(instrument)  # nada reconhecido: o formato mudou
        rejected += bad
    if not answered:
        raise UnexpectedFormat("histórico")
    if skipped:
        log("Tipos não disponíveis na sua conta: " + ", ".join(skipped))

    open_ids: list | None = []
    for instrument in INSTRUMENTS:
        if instrument in skipped:
            continue
        try:
            for p in broker.open_positions(int(balance_id), instrument):
                row = normalize.position(p, instrument, balance_id, names, is_open=True)
                batch.append(row)
                open_ids.append([row["instrument_type"], row["external_id"]])
                if len(batch) >= BATCH:
                    flush()
        except (RequestRefused, UnexpectedFormat, normalize.Rejected):
            open_ids = None  # o painel mostra "não informado" em vez de zero
            break
    # Relê o saldo no fim, para ficar coerente com as operações recém-lidas.
    account["available"] = str(broker.real_account()["amount"])
    flush(final=True, open_ids=open_ids, rejected=rejected)
    return new, rejected


class Worker(threading.Thread):
    """Mantém a conexão viva, com novas tentativas progressivas."""

    def __init__(self, panel: Panel, ssid: str, on_status: Callable[[str, str], None],
                 connect: Callable[[str], Broker] = Broker):
        super().__init__(daemon=True)
        self.panel, self.ssid, self.on_status, self._connect = panel, ssid, on_status, connect
        self._halt, self._wake = threading.Event(), threading.Event()
        self._manual_request = threading.Event()

    def sync_now(self) -> None:
        self._manual_request.set()
        self._wake.set()

    def stop(self) -> None:
        self._halt.set()
        self._wake.set()

    def _pause(self, seconds: float) -> None:
        self._wake.wait(seconds)
        self._wake.clear()

    def run(self) -> None:
        broker, names, failures, refused = None, {}, 0, 0
        next_sync = datetime.now(UTC)
        while not self._halt.is_set():
            wait = HEARTBEAT
            try:
                if broker is None:
                    self.on_status("connecting", "Conectando à IQ Option…")
                    broker = self._connect(self.ssid)
                    names = broker.asset_names()
                state = self.panel.heartbeat("ok")
                if state["command"] == "reconnect":
                    broker.close()
                    broker, next_sync = self._connect(self.ssid), datetime.now(UTC)
                if state["command"] or self._forced() or datetime.now(UTC) >= next_sync:
                    self.on_status("syncing", "Sincronizando…")
                    new, bad = synchronize(broker, self.panel, state["since"], names,
                                           lambda text: self.on_status("info", text))
                    next_sync = datetime.now(UTC) + timedelta(seconds=SYNC_EVERY)
                    extra = f" {bad} registro(s) recusado(s) por segurança." if bad else ""
                    self.on_status("ok", f"Sincronizado às {datetime.now():%H:%M:%S}. "
                                         f"{new} nova(s) operação(ões).{extra}")
                failures = refused = 0
            except SessionExpired:
                refused += 1
                if refused == 1:  # pode ser falha passageira: confirma numa conexão nova antes de pedir login
                    if broker:
                        broker.close()
                    broker = None
                    self._pause(5)
                    continue
                self._tell("session_expired")
                self.on_status("expired", "A sessão da IQ Option expirou. Entre novamente.")
                break
            except Revoked:
                self.on_status("revoked", "O painel desvinculou este conector. Faça o pareamento de novo.")
                break
            except PanelError as exc:
                failures += 1
                self.on_status("error", str(exc))
                wait = min(300, 15 * 2 ** min(failures, 5))
            except (BrokerError, UnexpectedFormat, NoRealAccount) as exc:
                failures += 1
                event, text = {
                    BrokerError: ("broker_unavailable", f"{exc} Nova tentativa em instantes."),
                    UnexpectedFormat: ("unexpected_format", "A IQ Option enviou dados em formato "
                                                            "desconhecido. Nada foi importado."),
                    NoRealAccount: ("no_real_account", "Nenhuma conta real encontrada. Contas "
                                                       "demonstrativas são ignoradas."),
                }[type(exc)]
                self._tell(event)
                self.on_status("error", text)
                if broker:
                    broker.close()
                broker = None
                wait = min(300, 10 * 2 ** min(failures, 5))
            if not self._halt.is_set():
                self._pause(wait)
        if broker:
            broker.close()
        if self._halt.is_set():
            self._tell("stopped")

    def _forced(self) -> bool:
        requested = self._manual_request.is_set()
        self._manual_request.clear()
        return requested

    def _tell(self, event: str) -> None:
        try:
            self.panel.heartbeat(event)
        except (PanelError, Revoked):
            pass
