"""Cliente do balanceador: junta estratégia de escolha, circuit breaker por backend,
health check periódico e retry/timeout real via httpx.AsyncClient.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

import httpx

from .circuit_breaker import CircuitBreaker, Estado
from .estrategias import Backend, Estrategia


@dataclass
class ResultadoRequisicao:
    sucesso: bool
    backend: str | None
    latencia_ms: float
    status_code: int | None
    tentativas: int
    erro: str | None = None


class BalanceadorCliente:
    def __init__(
        self,
        backends: list[Backend],
        estrategia: Estrategia,
        timeout_s: float = 2.0,
        max_tentativas: int = 3,
        usar_circuit_breaker: bool = True,
        limite_falhas_cb: int = 3,
        timeout_recuperacao_cb_s: float = 2.0,
    ):
        self.backends = {b.nome: b for b in backends}
        self.estrategia = estrategia
        self.timeout_s = timeout_s
        self.max_tentativas = max_tentativas
        self.usar_circuit_breaker = usar_circuit_breaker
        self.breakers = {
            b.nome: CircuitBreaker(limite_falhas_cb, timeout_recuperacao_cb_s) for b in backends
        }
        self._http: httpx.AsyncClient | None = None
        self._health_task: asyncio.Task | None = None

    async def __aenter__(self) -> "BalanceadorCliente":
        self._http = httpx.AsyncClient(timeout=self.timeout_s)
        return self

    async def __aexit__(self, *exc) -> None:
        await self.parar_health_check()
        if self._http is not None:
            await self._http.aclose()

    def _backends_disponiveis(self) -> list[Backend]:
        if not self.usar_circuit_breaker:
            return list(self.backends.values())
        return [b for b in self.backends.values() if self.breakers[b.nome].permite_chamada()]

    async def requisitar(self, caminho: str = "/trabalhar", chave: str | None = None) -> ResultadoRequisicao:
        inicio = time.perf_counter()
        ultimo_erro = None
        for tentativa in range(1, self.max_tentativas + 1):
            candidatos = self._backends_disponiveis()
            if not candidatos:
                return ResultadoRequisicao(
                    sucesso=False, backend=None, latencia_ms=(time.perf_counter() - inicio) * 1000,
                    status_code=None, tentativas=tentativa, erro="nenhum backend disponível (todos em open)",
                )
            escolhido = self.estrategia.escolher(candidatos, chave)
            escolhido.conexoes_ativas += 1
            try:
                resp = await self._http.get(f"{escolhido.url}{caminho}")
                if resp.status_code >= 500:
                    raise httpx.HTTPStatusError("falha do servidor", request=resp.request, response=resp)
                if self.usar_circuit_breaker:
                    self.breakers[escolhido.nome].registrar_sucesso()
                return ResultadoRequisicao(
                    sucesso=True, backend=escolhido.nome,
                    latencia_ms=(time.perf_counter() - inicio) * 1000,
                    status_code=resp.status_code, tentativas=tentativa,
                )
            except (httpx.HTTPStatusError, httpx.TransportError, httpx.TimeoutException) as e:
                ultimo_erro = str(e)
                if self.usar_circuit_breaker:
                    self.breakers[escolhido.nome].registrar_falha()
            finally:
                escolhido.conexoes_ativas -= 1
        return ResultadoRequisicao(
            sucesso=False, backend=None, latencia_ms=(time.perf_counter() - inicio) * 1000,
            status_code=None, tentativas=self.max_tentativas, erro=ultimo_erro,
        )

    async def _ciclo_health_check(self, intervalo_s: float) -> None:
        while True:
            await asyncio.sleep(intervalo_s)
            for b in self.backends.values():
                try:
                    resp = await self._http.get(f"{b.url}/saude", timeout=1.0)
                    if resp.status_code == 200:
                        b.vivo = True
                        self.breakers[b.nome].registrar_sucesso()
                    else:
                        b.vivo = False
                except (httpx.TransportError, httpx.TimeoutException):
                    b.vivo = False
                    self.breakers[b.nome].registrar_falha()

    def iniciar_health_check(self, intervalo_s: float = 1.0) -> None:
        if self._health_task is None:
            self._health_task = asyncio.create_task(self._ciclo_health_check(intervalo_s))

    async def parar_health_check(self) -> None:
        if self._health_task is not None:
            self._health_task.cancel()
            try:
                await self._health_task
            except asyncio.CancelledError:
                pass
            self._health_task = None

    def estado_breakers(self) -> dict[str, str]:
        return {nome: cb.estado.value for nome, cb in self.breakers.items()}
