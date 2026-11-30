"""Monta o cenário padrão do projeto: 5 backends reais em portas 9001-9005 com
capacidades/latências desiguais (de propósito, para expor diferenças entre
estratégias), sobe-os, roda uma rodada de carga com uma estratégia, mede e salva.
"""
from __future__ import annotations

import time

from .backend_server import ConfigBackend, ServidorEmThread, parar_servidores, subir_servidores
from .cliente import BalanceadorCliente
from .estrategias import Backend, todas_estrategias
from .gerador_carga import ConfigCarga, gerar_carga
from .metricas import calcular_metricas, salvar_rodada

PORTA_BASE = 9001

CENARIO_PADRAO = [
    ConfigBackend(nome="b1-rapido", porta=9001, base_latency_ms=30, capacidade_max=15, taxa_falha=0.0),
    ConfigBackend(nome="b2-rapido", porta=9002, base_latency_ms=35, capacidade_max=15, taxa_falha=0.0),
    ConfigBackend(nome="b3-medio", porta=9003, base_latency_ms=80, capacidade_max=10, taxa_falha=0.02),
    ConfigBackend(nome="b4-lento", porta=9004, base_latency_ms=200, capacidade_max=5, taxa_falha=0.05),
    ConfigBackend(nome="b5-instavel", porta=9005, base_latency_ms=60, capacidade_max=10, taxa_falha=0.15),
]


def subir_cenario_padrao() -> list[ServidorEmThread]:
    return subir_servidores(CENARIO_PADRAO)


def backends_do_cenario(configs: list[ConfigBackend] = CENARIO_PADRAO) -> list[Backend]:
    pesos = {"b1-rapido": 2, "b2-rapido": 2, "b3-medio": 1, "b4-lento": 1, "b5-instavel": 1}
    return [
        Backend(nome=c.nome, url=f"http://127.0.0.1:{c.porta}", peso=pesos.get(c.nome, 1))
        for c in configs
    ]


async def rodar_cenario(
    nome_estrategia: str,
    config_carga: ConfigCarga | None = None,
    usar_circuit_breaker: bool = True,
    salvar: bool = True,
) -> dict:
    estrategia = todas_estrategias()[nome_estrategia]
    backends = backends_do_cenario()
    config_carga = config_carga or ConfigCarga()

    async with BalanceadorCliente(backends, estrategia, usar_circuit_breaker=usar_circuit_breaker) as cliente:
        cliente.iniciar_health_check(intervalo_s=0.5)
        inicio = time.perf_counter()
        resultados = await gerar_carga(cliente, config_carga)
        duracao = time.perf_counter() - inicio

    metricas = calcular_metricas(resultados, duracao, nome_estrategia)
    if salvar:
        salvar_rodada(metricas)
    return metricas
