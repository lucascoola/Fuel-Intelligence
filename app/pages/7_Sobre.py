"""Página Sobre os dados: fontes, rótulos e limitações."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
import streamlit as st

import utils as u

u.configurar("Sobre os dados", "ℹ️")
st.title("Sobre os dados")
m = u.meta()
st.markdown(f"Dados de preços até a semana de **{m['preco_ultima_semana']}** (a série começa em {m['preco_primeira_semana']}). População de {m['ano_populacao']}, vendas municipais de {m['ano_vendas']}.")

st.subheader("Fontes (todas públicas)")
st.dataframe(pd.DataFrame([
    ["ANP, levantamento de preços", "Preços ao consumidor por posto e semana (amostra de municípios)", "Real"],
    ["ANP, cadastro de revendedores", "Postos autorizados por município", "Real"],
    ["ANP, vendas por município e UF", "Litros vendidos por ano (município) e por mês (UF)", "Real (com tratamento nosso nos códigos)"],
    ["IBGE (SIDRA e malhas)", "População, PIB municipal e contornos dos municípios", "Real"],
    ["Banco Central (SGS)", "Dólar, IPCA e Selic", "Real"],
    ["CONFAZ", "ICMS ad rem sobre gasolina e diesel", "Real (digitado manualmente)"],
    ["OpenStreetMap", "Camada visual de postos (não usada nas contagens)", "Real (cobertura parcial)"],
], columns=["Fonte", "O que traz", "Classificação"]), hide_index=True, width="stretch")

st.subheader("Como ler os rótulos")
st.markdown("- **Real:** como publicado pela fonte.\n- **Derivado:** calculado por nós a partir de dado real (médias, razões, alertas, grupos).\n"
            "- **Estimado:** projeção estatística (previsões).\n- **Simulado:** usado só em testes do método, nunca em resultados.")

st.subheader("Limitações importantes")
st.markdown("""
- **Preços:** a ANP pesquisa uma amostra de cerca de 460 municípios por semana. Médias de UFs com poucos postos oscilam muito, e a composição da amostra muda ao longo do tempo. Não há coleta de 24/08 a 12/10 de 2020. O preço de compra vem vazio na fonte, então **não há análise de margem**.
- **Cobertura de produtos:** preços de GLP, GNV, gasolina aditivada e diesel S500 têm amostra menor que os três principais e aparecem só nas páginas Visão geral e Preços. Anomalias e previsão cobrem gasolina comum, etanol e diesel S10. Consumo (vendas) cobre todos os produtos da ANP no nível de UF, e gasolina, etanol, diesel e GLP no nível de município.
- **Preço nacional** é uma média das UFs ponderada pelo número de postos pesquisados, não uma estatística oficial da ANP. Semanas em que poucas UFs têm amostra suficiente ficam em branco, para não distorcer a média.
- **Vendas:** são registradas no município da distribuidora, não necessariamente onde o combustível é consumido. Litros por habitante altos ou baixos podem refletir isso. Códigos de município anteriores a 2000 foram resolvidos por nome e UF, e cerca de 0,15% das linhas ficou de fora.
- **População:** as estimativas do IBGE não existem para 2022 e 2023, e há quebra de base com o Censo.
- **Densidade de postos:** usa o cadastro atual da ANP com população e vendas de anos diferentes: serve para comparar municípios.
- **ICMS:** só o ad rem a partir de mai/2023 está carregado. A relação com o preço é descritiva, sem prova de causa.
- **Anomalias:** só detectam desvios de pelo menos 10% a 15%. São candidatos a investigação, não erros confirmados.
- **Previsão:** o modelo só é usado quando bate a previsão ingênua na validação. Choques de política e câmbio não são previsíveis.
""")
u.rodape()
