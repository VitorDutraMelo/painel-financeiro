"""Bullex. Verificado em 20/12/2026: OAuth em api.trade.bull-ex.com e WebSocket em ws.trade.bull-ex.com."""
from .quadcode import Quadcode


class Bullex(Quadcode):
    key, name = "bullex", "Bullex"
    api, ws = "https://api.trade.bull-ex.com", "https://ws.trade.bull-ex.com/echo/websocket"
