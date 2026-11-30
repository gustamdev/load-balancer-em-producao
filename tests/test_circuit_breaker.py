import time

from balanceador.circuit_breaker import CircuitBreaker, Estado


def test_abre_apos_limite_de_falhas():
    cb = CircuitBreaker(limite_falhas=3, timeout_recuperacao_s=0.2)
    assert cb.estado == Estado.CLOSED
    cb.registrar_falha()
    cb.registrar_falha()
    assert cb.estado == Estado.CLOSED
    cb.registrar_falha()
    assert cb.estado == Estado.OPEN
    assert cb.permite_chamada() is False


def test_half_open_apos_timeout_e_fecha_com_sucesso():
    cb = CircuitBreaker(limite_falhas=1, timeout_recuperacao_s=0.05)
    cb.registrar_falha()
    assert cb.estado == Estado.OPEN
    time.sleep(0.07)
    assert cb.permite_chamada() is True
    assert cb.estado == Estado.HALF_OPEN
    cb.registrar_sucesso()
    assert cb.estado == Estado.CLOSED


def test_half_open_falha_reabre():
    cb = CircuitBreaker(limite_falhas=1, timeout_recuperacao_s=0.05)
    cb.registrar_falha()
    time.sleep(0.07)
    cb.permite_chamada()
    cb.registrar_falha()
    assert cb.estado == Estado.OPEN
