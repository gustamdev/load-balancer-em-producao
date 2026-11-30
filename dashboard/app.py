"""Dashboard Streamlit: lê as rodadas salvas em data/runs/*.json e compara estratégias.

Rodar: streamlit run dashboard/app.py
"""
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from balanceador.metricas import carregar_rodadas

st.set_page_config(page_title="Balanceamento de Carga", layout="wide")
st.title("Balanceamento de carga HTTP — comparação de estratégias")
st.caption("Dados reais de rodadas de teste de carga contra backends FastAPI locais (não é simulação).")

rodadas = carregar_rodadas()

if not rodadas:
    st.warning("Nenhuma rodada encontrada em data/runs/. Execute os notebooks em notebooks/ primeiro.")
    st.stop()

df = pd.DataFrame(rodadas)

st.subheader("Tabela comparativa")
colunas = [
    "estrategia", "total_requisicoes", "sucesso", "falhas", "taxa_erro_pct",
    "latencia_p50_ms", "latencia_p95_ms", "latencia_p99_ms", "throughput_rps", "total_retentativas",
]
st.dataframe(df[colunas].sort_values("latencia_p95_ms"), use_container_width=True)

col1, col2 = st.columns(2)
with col1:
    st.subheader("Latência p95 por estratégia")
    st.bar_chart(df.set_index("estrategia")["latencia_p95_ms"])
with col2:
    st.subheader("Throughput (req/s) por estratégia")
    st.bar_chart(df.set_index("estrategia")["throughput_rps"])

st.subheader("Distribuição de requisições por backend (última rodada de cada estratégia)")
ultima_por_estrategia = df.sort_values("estrategia").groupby("estrategia").tail(1)
for _, row in ultima_por_estrategia.iterrows():
    dist = row["distribuicao_por_backend"]
    if isinstance(dist, dict) and dist:
        st.write(f"**{row['estrategia']}**")
        st.bar_chart(pd.Series(dist))
