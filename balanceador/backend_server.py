"""Backend HTTP real (FastAPI) usado como "servidor de aplicação" atrás do balanceador.

Cada instância sobe num processo/thread com uvicorn numa porta própria. O endpoint
`/trabalhar` dorme `base_latency_ms` (simulando processamento real), falha com 500
de acordo com `taxa_falha`, e devolve 503 se já tiver `capacidade_max` requisições
simultâneas em andamento (sobrecarga real, não simulada).
"""
from __future__ import annotations

import asyncio
import random
import threading
import time
from dataclasses import dataclass, field

import uvicorn
from fastapi import FastAPI, HTTPException


@dataclass
class ConfigBackend:
    nome: str
    porta: int
    base_latency_ms: float = 50.0
    jitter_ms: float = 10.0
    capacidade_max: int = 20
    taxa_falha: float = 0.0  # 0.0 a 1.0


def criar_app(config: ConfigBackend) -> FastAPI:
    app = FastAPI(title=f"backend-{config.nome}")
    estado = {"em_andamento": 0, "total_recebidas": 0, "total_falhas": 0}
    app.state.estado = estado
    app.state.config = config
    lock = asyncio.Lock()

    @app.get("/saude")
    async def saude():
        return {"status": "ok", "nome": config.nome, "em_andamento": estado["em_andamento"]}

    @app.get("/trabalhar")
    async def trabalhar():
        async with lock:
            if estado["em_andamento"] >= config.capacidade_max:
                raise HTTPException(status_code=503, detail="capacidade excedida")
            estado["em_andamento"] += 1
            estado["total_recebidas"] += 1
        try:
            latencia = max(0.0, config.base_latency_ms + random.uniform(-config.jitter_ms, config.jitter_ms))
            await asyncio.sleep(latencia / 1000.0)
            if random.random() < config.taxa_falha:
                estado["total_falhas"] += 1
                raise HTTPException(status_code=500, detail="falha simulada")
            return {"backend": config.nome, "latencia_ms": round(latencia, 2)}
        finally:
            estado["em_andamento"] -= 1

    return app


class ServidorEmThread:
    """Sobe um backend FastAPI real em thread própria via uvicorn, sem bloquear o processo."""

    def __init__(self, config: ConfigBackend):
        self.config = config
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None

    def iniciar(self) -> None:
        app = criar_app(self.config)
        cfg = uvicorn.Config(app, host="127.0.0.1", port=self.config.porta, log_level="warning")
        self._server = uvicorn.Server(cfg)
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self._thread.start()
        # espera o socket abrir (checagem real, não sleep arbitrário)
        for _ in range(100):
            if getattr(self._server, "started", False):
                return
            time.sleep(0.05)
        raise RuntimeError(f"servidor {self.config.nome} não iniciou em tempo")

    def parar(self) -> None:
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=5)


def subir_servidores(configs: list[ConfigBackend]) -> list[ServidorEmThread]:
    servidores = [ServidorEmThread(c) for c in configs]
    for s in servidores:
        s.iniciar()
    return servidores


def parar_servidores(servidores: list[ServidorEmThread]) -> None:
    for s in servidores:
        s.parar()
