"""IQ Option. Verificado em 20/12/2026: OAuth em api.iqoption.com e WebSocket em ws.iqoption.com."""
from .quadcode import Quadcode


class IQOption(Quadcode):
    key, name = "iqoption", "IQ Option"
    api, ws = "https://api.iqoption.com", "https://ws.iqoption.com/echo/websocket"
