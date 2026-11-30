"""Circuit breaker por backend: closed -> open -> half-open -> closed.

- closed: passa tudo, conta falhas consecutivas.
- open: bloqueia chamadas até `timeout_recuperacao_s` passar.
- half-open: deixa 1 chamada de teste passar; sucesso fecha, falha reabre.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from enum import Enum


class Estado(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass
class CircuitBreaker:
    limite_falhas: int = 3
    timeout_recuperacao_s: float = 2.0

    def __post_init__(self):
        self.estado = Estado.CLOSED
        self.falhas_consecutivas = 0
        self.abriu_em: float | None = None
        self.sonda_em_voo = False

    def permite_chamada(self) -> bool:
        if self.estado == Estado.CLOSED:
            return True
        if self.estado == Estado.OPEN:
            if self.abriu_em is not None and time.monotonic() - self.abriu_em >= self.timeout_recuperacao_s:
                self.estado = Estado.HALF_OPEN
                self.sonda_em_voo = True
                return True
            return False
        # HALF_OPEN: só deixa passar a sonda já em voo; demais ficam bloqueadas até ela resolver
        return False

    def registrar_sucesso(self) -> None:
        self.falhas_consecutivas = 0
        self.estado = Estado.CLOSED
        self.abriu_em = None
        self.sonda_em_voo = False

    def registrar_falha(self) -> None:
        self.falhas_consecutivas += 1
        if self.estado == Estado.HALF_OPEN:
            self.sonda_em_voo = False
            self._abrir()
            return
        if self.falhas_consecutivas >= self.limite_falhas:
            self._abrir()

    def _abrir(self) -> None:
        self.estado = Estado.OPEN
        self.abriu_em = time.monotonic()
        self.falhas_consecutivas = 0
