"""Uma só instância por usuário do computador. Abrir de novo apenas mostra a que já existe."""
import os
from pathlib import Path

FOLDER = Path.home() / ".conector-iqoption"


class Instance:
    def __init__(self, folder: Path = FOLDER):
        folder.mkdir(parents=True, exist_ok=True)
        self._signal = folder / "mostrar"
        self._file = open(folder / "instancia", "a+b")  # noqa: SIM115 - a trava dura enquanto o programa vive
        self.first = self.acquire()
        if self.first:
            self._signal.unlink(missing_ok=True)
        else:
            self._signal.touch()

    def acquire(self) -> bool:
        # O sistema solta a trava sozinho se o programa for encerrado à força.
        try:
            if os.name == "nt":
                import msvcrt
                self._file.seek(0)
                msvcrt.locking(self._file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
        return True

    def asked_to_show(self) -> bool:
        if not self._signal.exists():
            return False
        self._signal.unlink(missing_ok=True)
        return True

    def close(self) -> None:
        self._file.close()
