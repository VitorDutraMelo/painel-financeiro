"""Corretoras disponíveis. Para incluir outra: um arquivo com o contrato de contract.py e uma linha aqui."""
from typing import Literal

from .bullex import Bullex
from .contract import Adapter
from .iqoption import IQOption

Key = Literal["iqoption", "bullex"]
ADAPTERS: dict[str, Adapter] = {a.key: a for a in (IQOption(), Bullex())}
NAMES = {k: a.name for k, a in ADAPTERS.items()}
