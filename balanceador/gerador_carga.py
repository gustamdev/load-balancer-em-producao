"""Gerador de carga assíncrono: dispara requisições reais contra o `BalanceadorCliente`
em 3 padrões de chegada, limitando concorrência com semaphore.
"""
from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass

from .cliente import BalanceadorCliente, ResultadoRequisicao


@dataclass
class ConfigCarga:
    total_requisicoes: int = 300
    concorrencia_max: int = 20
    padrao: str = "constante"  # "constante" | "poisson" | "rajada"
    taxa_rps: float = 50.0  # requisições/segundo (média, para poisson/constante)
    tamanho_rajada: int = 30
    intervalo_entre_rajadas_s: float = 1.0


async def _intervalo(padrao: str, taxa_rps: float, i: int, tamanho_rajada: int, intervalo_rajada: float) -> float:
    if padrao == "constante":
        return 1.0 / taxa_rps
    if padrao == "poisson":
        return random.expovariate(taxa_rps)
    if padrao == "rajada":
        return 0.0 if i % tamanho_rajada != 0 else intervalo_rajada
    raise ValueError(f"padrao desconhecido: {padrao}")


async def gerar_carga(cliente: BalanceadorCliente, config: ConfigCarga) -> list[ResultadoRequisicao]:
    resultados: list[ResultadoRequisicao] = []
    semaforo = asyncio.Semaphore(config.concorrencia_max)

    async def _uma_requisicao(chave: str) -> None:
        async with semaforo:
            r = await cliente.requisitar(chave=chave)
            resultados.append(r)

    tarefas = []
    for i in range(config.total_requisicoes):
        espera = await _intervalo(config.padrao, config.taxa_rps, i, config.tamanho_rajada, config.intervalo_entre_rajadas_s)
        if espera > 0:
            await asyncio.sleep(espera)
        tarefas.append(asyncio.create_task(_uma_requisicao(chave=f"cliente-{i % 50}")))

    await asyncio.gather(*tarefas)
    return resultados
