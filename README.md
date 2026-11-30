# Load Balancer em Produção

Projeto de aprendizado que implementa e mede, com backends HTTP reais, os principais algoritmos de balanceamento de carga e os mecanismos de resiliência que os rodeiam.

**Stack**: Python 3.12, FastAPI + Uvicorn (backends e health check), httpx.AsyncClient (cliente), asyncio (gerador de carga), pandas/numpy (métricas), Streamlit (dashboard).

## O que o projeto mostra

- 5 "backends" FastAPI reais (não simulados), cada um subindo em sua própria thread/porta (9001-9005), com `base_latency_ms`, `capacidade_max` (concorrência simultânea) e `taxa_falha` configuráveis.
- 6 algoritmos de balanceamento intercambiáveis: round robin, weighted round robin, random, least connections, power of two random choices, consistent hashing (com anel e réplicas virtuais).
- Health check periódico + circuit breaker por backend (closed → open → half-open → closed), com retry e timeout reais no cliente via `httpx.AsyncClient`.
- Gerador de carga `asyncio` com 3 padrões de chegada (constante, Poisson, rajada) e controle de concorrência via `asyncio.Semaphore`.
- Métricas reais por rodada: p50/p95/p99 de latência, taxa de erro, throughput, distribuição de requisições por backend e número de retentativas — salvas em `data/runs/*.json`.
- Dashboard Streamlit lendo os JSONs salvos para comparar estratégias.

## Resultados

Números reais, gerados executando os notebooks localmente contra os backends FastAPI (sem nenhuma chamada externa).

### O problema sem balanceamento (notebook 01)

Um único backend (capacidade máxima = 5 requisições simultâneas) recebendo carga constante:

| estrategia | total_requisicoes | taxa_erro_pct | latencia_p50_ms | latencia_p95_ms | latencia_p99_ms | throughput_rps | total_retentativas |
|:---|---:|---:|---:|---:|---:|---:|---:|
| sem_balanceamento_10rps | 80 | 0.0 | 107.18 | 117.17 | 118.80 | 9.74 | 0 |
| sem_balanceamento_60rps | 200 | 17.0 | 105.61 | 117.61 | 121.27 | 53.81 | 109 |

A 10 req/s está tudo bem. A 60 req/s (acima da capacidade do único servidor) a taxa de erro sobe para **17%**, mesmo com retries — é esse problema que o balanceamento resolve.

### Comparação final de estratégias (notebook 05)

Mesmo cenário (5 backends com latência/capacidade desiguais) e mesma carga (400 requisições, padrão Poisson, ~70 req/s), circuit breaker ligado, para todas as estratégias:

| estrategia | total_requisicoes | taxa_erro_pct | latencia_p50_ms | latencia_p95_ms | latencia_p99_ms | throughput_rps | total_retentativas |
|:---|---:|---:|---:|---:|---:|---:|---:|
| least_connections | 400 | 0.00 | 43.63 | 199.89 | 211.42 | 62.98 | 17 |
| power_of_two_choices | 400 | 0.00 | 57.75 | 210.85 | 219.06 | 67.00 | 20 |
| weighted_round_robin | 400 | 0.00 | 48.64 | 213.21 | 218.68 | 64.46 | 14 |
| random | 400 | 0.00 | 66.82 | 213.87 | 271.21 | 59.22 | 19 |
| round_robin | 400 | 0.00 | 69.92 | 216.05 | 271.09 | 63.14 | 21 |
| consistent_hashing | 400 | 0.75 | 67.93 | 217.30 | 229.66 | 63.44 | 28 |

`least_connections` vence em latência mediana (lê o estado real de carga). `consistent_hashing` sacrifica um pouco de erro/latência em troca de afinidade de chave estável — trade-off esperado, não é "pior" estrategicamente.

### Resiliência: circuit breaker (notebook 04)

Mesmo cenário e carga, com `b5-instavel` falhando 15% das vezes:

| cenario | taxa_erro_pct | latencia_p95_ms | total_retentativas | throughput_rps |
|:---|---:|---:|---:|---:|
| sem_circuit_breaker | 0.00 | 212.39 | 17 | 53.85 |
| com_circuit_breaker | 0.00 | 214.44 | 11 | 55.94 |

Com o circuit breaker, menos retentativas são desperdiçadas em backends que já falharam (ele para de tentar o backend instável por um tempo): 11 retentativas contra 17 no mesmo cenário.

## Notebooks

1. [`01_setup_sem_balanceamento.ipynb`](notebooks/01_setup_sem_balanceamento.ipynb) — sobe um único backend real e mostra o problema: sob carga acima da capacidade, latência e erro sobem.
2. [`02_algoritmos_estaticos.ipynb`](notebooks/02_algoritmos_estaticos.ipynb) — compara round robin, weighted round robin e random num cenário de 5 backends desiguais.
3. [`03_algoritmos_dinamicos.ipynb`](notebooks/03_algoritmos_dinamicos.ipynb) — compara least connections, power of two choices e consistent hashing com os estáticos, sob a mesma carga desigual.
4. [`04_resiliencia.ipynb`](notebooks/04_resiliencia.ipynb) — injeta falhas reais e mede a diferença entre rodar com e sem circuit breaker, e observa health check + recuperação.
5. [`05_comparacao_final_dashboard.ipynb`](notebooks/05_comparacao_final_dashboard.ipynb) — roda todas as 6 estratégias no mesmo cenário, gera a tabela comparativa final (a mesma acima) e aponta para o dashboard.

## Rodando o projeto

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# roda os testes unitários (circuit breaker, estratégias)
pytest -q

# executa os notebooks de ponta a ponta (sobe os backends locais, roda carga real, salva data/runs/*.json)
jupyter nbconvert --to notebook --execute --inplace notebooks/*.ipynb

# dashboard de comparação
streamlit run dashboard/app.py
```

Tudo roda em `localhost`: nenhuma API externa, nenhum custo, nenhuma dependência de rede.

## Estrutura

```
balanceador/            # módulo reutilizável, importado pelos notebooks e pelo dashboard
├── backend_server.py   # app FastAPI de backend + runner em thread
├── estrategias.py       # 6 algoritmos de balanceamento
├── circuit_breaker.py   # closed/open/half-open
├── cliente.py           # BalanceadorCliente: escolha + retry/timeout + health check
├── gerador_carga.py      # padrões de chegada (constante/poisson/rajada) com semaphore
├── metricas.py           # p50/p95/p99, taxa de erro, distribuição, persistência em JSON
└── orquestrador.py        # monta o cenário padrão de 5 backends e roda uma rodada completa
notebooks/               # 01 a 05, progressivos, cada um rodando carga real
dashboard/app.py          # Streamlit lendo data/runs/*.json
data/runs/                # resultados reais de cada rodada (JSON)
tests/                    # testes unitários de estratégias e circuit breaker
```
