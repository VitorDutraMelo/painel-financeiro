"""Guarda resultados caros enquanto os dados do usuário não mudam.

A chave inclui `data_version`, que muda no banco a cada alteração de operações, saldos ou
movimentações. Por isso nunca devolve dado antigo, mesmo com mais de uma instância.
"""
from collections import OrderedDict
from collections.abc import Callable, Hashable

_MAX = 256
_data: OrderedDict[Hashable, object] = OrderedDict()


def memo[R](key: Hashable, compute: Callable[[], R]) -> R:
    if key in _data:
        _data.move_to_end(key)
        return _data[key]
    value = _data[key] = compute()
    while len(_data) > _MAX:
        _data.popitem(last=False)
    return value
