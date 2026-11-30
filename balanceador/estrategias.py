"""Algoritmos de balanceamento de carga, intercambiáveis via a interface `Estrategia`.

Cada estratégia recebe a lista de backends VIVOS (já filtrada pelo circuit breaker)
e devolve um escolhido. Estratégias dinâmicas leem `conexoes_ativas`, atualizado
pelo cliente HTTP em tempo real.
"""
from __future__ import annotations

import bisect
import hashlib
import random
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class Backend:
    nome: str
    url: str
    peso: int = 1
    conexoes_ativas: int = 0
    vivo: bool = True


class Estrategia(ABC):
    nome: str = "base"

    @abstractmethod
    def escolher(self, backends: list[Backend], chave: str | None = None) -> Backend:
        ...


class RoundRobin(Estrategia):
    nome = "round_robin"

    def __init__(self):
        self._i = 0

    def escolher(self, backends: list[Backend], chave: str | None = None) -> Backend:
        if not backends:
            raise ValueError("nenhum backend disponível")
        b = backends[self._i % len(backends)]
        self._i += 1
        return b


class WeightedRoundRobin(Estrategia):
    """Round robin ponderado: backend com peso 3 recebe 3x mais requisições que peso 1."""

    nome = "weighted_round_robin"

    def __init__(self):
        self._contador: dict[str, int] = {}

    def escolher(self, backends: list[Backend], chave: str | None = None) -> Backend:
        if not backends:
            raise ValueError("nenhum backend disponível")
        # escolhe o backend cujo "crédito acumulado / peso" está mais baixo
        melhor = min(backends, key=lambda b: self._contador.get(b.nome, 0) / b.peso)
        self._contador[melhor.nome] = self._contador.get(melhor.nome, 0) + 1
        return melhor


class Random(Estrategia):
    nome = "random"

    def escolher(self, backends: list[Backend], chave: str | None = None) -> Backend:
        if not backends:
            raise ValueError("nenhum backend disponível")
        return random.choice(backends)


class LeastConnections(Estrategia):
    nome = "least_connections"

    def escolher(self, backends: list[Backend], chave: str | None = None) -> Backend:
        if not backends:
            raise ValueError("nenhum backend disponível")
        return min(backends, key=lambda b: b.conexoes_ativas)


class PowerOfTwoChoices(Estrategia):
    """Sorteia 2 backends e escolhe o menos carregado. Quase tão bom quanto least-connections
    global, mas barato: não precisa de estado central consistente."""

    nome = "power_of_two_choices"

    def escolher(self, backends: list[Backend], chave: str | None = None) -> Backend:
        if not backends:
            raise ValueError("nenhum backend disponível")
        if len(backends) == 1:
            return backends[0]
        a, b = random.sample(backends, 2)
        return a if a.conexoes_ativas <= b.conexoes_ativas else b


class ConsistentHashing(Estrategia):
    """Hashing consistente com réplicas virtuais no anel: mesma chave sempre cai
    no mesmo backend (útil para afinidade de sessão/cache), e remoção de um backend
    só realoca as chaves daquele trecho do anel."""

    nome = "consistent_hashing"

    def __init__(self, replicas: int = 100):
        self.replicas = replicas

    @staticmethod
    def _hash(chave: str) -> int:
        return int(hashlib.md5(chave.encode()).hexdigest(), 16)

    def _montar_anel(self, backends: list[Backend]) -> tuple[list[int], dict[int, Backend]]:
        anel: dict[int, Backend] = {}
        for b in backends:
            for r in range(self.replicas):
                h = self._hash(f"{b.nome}-{r}")
                anel[h] = b
        pontos = sorted(anel.keys())
        return pontos, anel

    def escolher(self, backends: list[Backend], chave: str | None = None) -> Backend:
        if not backends:
            raise ValueError("nenhum backend disponível")
        chave = chave or str(random.random())
        pontos, anel = self._montar_anel(backends)
        h = self._hash(chave)
        i = bisect.bisect_right(pontos, h) % len(pontos)
        return anel[pontos[i]]


def todas_estrategias() -> dict[str, Estrategia]:
    """Fábrica: uma instância nova por estratégia (evita estado compartilhado entre testes)."""
    return {
        "round_robin": RoundRobin(),
        "weighted_round_robin": WeightedRoundRobin(),
        "random": Random(),
        "least_connections": LeastConnections(),
        "power_of_two_choices": PowerOfTwoChoices(),
        "consistent_hashing": ConsistentHashing(),
    }
