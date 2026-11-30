"""Cálculo de métricas de uma rodada de teste de carga e persistência em data/runs/*.json."""
from __future__ import annotations

import json
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import numpy as np

from .cliente import ResultadoRequisicao

RAIZ_DADOS = Path(__file__).resolve().parent.parent / "data" / "runs"


def calcular_metricas(resultados: list[ResultadoRequisicao], duracao_total_s: float, estrategia: str) -> dict:
    latencias = np.array([r.latencia_ms for r in resultados]) if resultados else np.array([0.0])
    sucesso = [r for r in resultados if r.sucesso]
    falha = [r for r in resultados if not r.sucesso]
    distribuicao = Counter(r.backend for r in sucesso if r.backend)
    retentativas = sum(r.tentativas - 1 for r in resultados)

    return {
        "estrategia": estrategia,
        "total_requisicoes": len(resultados),
        "sucesso": len(sucesso),
        "falhas": len(falha),
        "taxa_erro_pct": round(100 * len(falha) / len(resultados), 2) if resultados else 0.0,
        "latencia_p50_ms": round(float(np.percentile(latencias, 50)), 2),
        "latencia_p95_ms": round(float(np.percentile(latencias, 95)), 2),
        "latencia_p99_ms": round(float(np.percentile(latencias, 99)), 2),
        "latencia_media_ms": round(float(np.mean(latencias)), 2),
        "throughput_rps": round(len(resultados) / duracao_total_s, 2) if duracao_total_s > 0 else 0.0,
        "distribuicao_por_backend": dict(distribuicao),
        "total_retentativas": retentativas,
        "duracao_total_s": round(duracao_total_s, 3),
    }


def salvar_rodada(metricas: dict, nome_arquivo: str | None = None) -> Path:
    RAIZ_DADOS.mkdir(parents=True, exist_ok=True)
    if nome_arquivo is None:
        ts = time.strftime("%Y%m%d-%H%M%S")
        nome_arquivo = f"{ts}_{metricas['estrategia']}.json"
    caminho = RAIZ_DADOS / nome_arquivo
    caminho.write_text(json.dumps(metricas, indent=2, ensure_ascii=False))
    return caminho


def carregar_rodadas() -> list[dict]:
    if not RAIZ_DADOS.exists():
        return []
    rodadas = []
    for arq in sorted(RAIZ_DADOS.glob("*.json")):
        rodadas.append(json.loads(arq.read_text()))
    return rodadas
