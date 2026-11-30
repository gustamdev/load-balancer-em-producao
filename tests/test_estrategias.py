from balanceador.estrategias import (
    Backend,
    ConsistentHashing,
    LeastConnections,
    PowerOfTwoChoices,
    RoundRobin,
    WeightedRoundRobin,
)


def _backends():
    return [Backend(nome="a", url="http://a"), Backend(nome="b", url="http://b"), Backend(nome="c", url="http://c")]


def test_round_robin_distribui_igual():
    bs = _backends()
    rr = RoundRobin()
    escolhas = [rr.escolher(bs).nome for _ in range(9)]
    assert escolhas.count("a") == 3
    assert escolhas.count("b") == 3
    assert escolhas.count("c") == 3


def test_weighted_round_robin_respeita_peso():
    bs = [Backend(nome="pesado", url="x", peso=3), Backend(nome="leve", url="y", peso=1)]
    wrr = WeightedRoundRobin()
    escolhas = [wrr.escolher(bs).nome for _ in range(8)]
    assert escolhas.count("pesado") == 6
    assert escolhas.count("leve") == 2


def test_least_connections_escolhe_menos_carregado():
    bs = _backends()
    bs[0].conexoes_ativas = 5
    bs[1].conexoes_ativas = 1
    bs[2].conexoes_ativas = 3
    assert LeastConnections().escolher(bs).nome == "b"


def test_power_of_two_choices_nunca_escolhe_pior_sempre():
    bs = _backends()
    bs[0].conexoes_ativas = 100
    bs[1].conexoes_ativas = 0
    bs[2].conexoes_ativas = 0
    p2 = PowerOfTwoChoices()
    escolhas = {p2.escolher(bs).nome for _ in range(50)}
    assert "a" not in escolhas or len(escolhas) > 1  # estatisticamente "a" raramente ganha


def test_consistent_hashing_mesma_chave_mesmo_backend():
    bs = _backends()
    ch = ConsistentHashing()
    primeiro = ch.escolher(bs, chave="usuario-42").nome
    for _ in range(10):
        assert ch.escolher(bs, chave="usuario-42").nome == primeiro


def test_consistent_hashing_remocao_realoca_so_uma_fracao():
    bs = _backends()
    ch = ConsistentHashing()
    chaves = [f"c{i}" for i in range(200)]
    antes = {k: ch.escolher(bs, chave=k).nome for k in chaves}
    bs_sem_c = [b for b in bs if b.nome != "c"]
    depois = {k: ch.escolher(bs_sem_c, chave=k).nome for k in chaves}
    mudou = sum(1 for k in chaves if antes[k] != depois[k])
    # só quem apontava para "c" deveria mudar; o resto do anel fica estável
    assert mudou == sum(1 for k in chaves if antes[k] == "c")
