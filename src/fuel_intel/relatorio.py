"""Gera o texto do relatório executivo a partir dos Parquets do painel.

Todos os números são calculados dos dados (nada digitado à mão).
A função `montar` recebe DataFrames, então pode ser testada com dados sintéticos.
"""
from __future__ import annotations

import pandas as pd

NOMES = {"GASOLINA_C": "Gasolina comum (C)", "GASOLINA_C_ADITIVADA": "Gasolina C aditivada",
         "ETANOL_HIDRATADO": "Etanol hidratado", "DIESEL_S10": "Diesel S10", "DIESEL_S500": "Diesel S500"}


def brl(x: float) -> str:
    return f"R$ {x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def f1(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


def pct(x: float | None) -> str:
    return "n/d" if x is None or pd.isna(x) else f"{x:+.1f}%".replace(".", ",")


def _variacao(s: pd.Series, semanas: int) -> float | None:
    s = s.dropna()           # mesma regra do painel: conta só semanas com dado
    return None if len(s) <= semanas else (s.iloc[-1] / s.iloc[-1 - semanas] - 1) * 100


def tabela_md(df: pd.DataFrame) -> str:
    cab = "| " + " | ".join(df.columns) + " |\n|" + "---|" * len(df.columns) + "\n"
    return cab + "\n".join("| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)) + "\n"


def secao_precos(nac: pd.DataFrame) -> str:
    nac = nac[nac["preco"].notna()].sort_values("semana")
    linhas = []
    for p, nome in NOMES.items():
        s = nac[nac["produto"] == p].set_index("semana")["preco"]
        if s.empty:
            continue
        linhas.append([nome, str(pd.Timestamp(s.index[-1]).date()), brl(s.iloc[-1]), pct(_variacao(s, 4)), pct(_variacao(s, 52))])
    out = tabela_md(pd.DataFrame(linhas, columns=["Produto", "Última semana com dado", "Preço nacional", "4 semanas", "52 semanas"]))
    g = nac[nac["produto"] == "GASOLINA_C"].set_index("semana")["preco"]
    e = nac[nac["produto"] == "ETANOL_HIDRATADO"].set_index("semana")["preco"]
    comum = g.index.intersection(e.index)
    if len(comum):
        par = (e[comum] / g[comum])
        out += (f"\nParidade etanol/gasolina: **{f1(par.iloc[-1]*100)}%** na última semana comum, contra média histórica de {f1(par.mean()*100)}%. "
                "Abaixo de 70% o etanol costuma compensar; esse limiar é uma regra prática, não uma garantia.\n")
    return out


def secao_ufs(uf: pd.DataFrame) -> str:
    d = uf[(uf["produto"] == "GASOLINA_C") & (uf["n_postos"] >= 30)]
    if d.empty:
        return "Sem UFs com amostra suficiente.\n"
    sem = d["semana"].max()
    d = d[d["semana"] == sem].sort_values("preco_medio")
    f = lambda x: ", ".join(f"{r.uf} ({brl(r.preco_medio)})" for r in x.itertuples())
    return (f"Na semana de {pd.Timestamp(sem).date()}, entre as {len(d)} UFs com ao menos 30 postos pesquisados, "
            f"as mais baratas para gasolina C foram {f(d.head(3))}; as mais caras, {f(d.tail(3).iloc[::-1])}. "
            f"A amplitude é de {brl(d['preco_medio'].max() - d['preco_medio'].min())}.\n")


def _nome_venda(p: str) -> str:
    n = p.replace("_", " ").capitalize()
    return n.replace("Glp", "GLP").replace("Gnv", "GNV").replace("Gasolina c", "Gasolina C")


def secao_consumo(c: pd.DataFrame) -> str:
    meses = c.groupby("ano")["mes"].nunique()
    completos = meses[meses == 12]
    if completos.empty:
        return "Nenhum ano completo disponível.\n"
    ano = int(completos.index.max())
    v = c[c["ano"] == ano].groupby("produto")["volume_m3"].sum().sort_values(ascending=False) / 1000
    t = pd.DataFrame({"Produto": [_nome_venda(x) for x in v.index], "Volume (mil m³)": [f"{x:,.0f}".replace(",", ".") for x in v.values]})
    return (f"Último ano completo: **{ano}**. São vendas das distribuidoras, não consumo final. "
            "GLP e GNV têm unidades próprias; confira antes de comparar.\n\n" + tabela_md(t))


def secao_anomalias(a: pd.DataFrame, av: pd.DataFrame) -> str:
    t = a.groupby("produto")["alertas"].sum().sort_values(ascending=False)
    out = "Alertas de preço (posto × semana) no histórico: " + "; ".join(f"{NOMES.get(p, p)}: {int(n):,}".replace(",", ".") for p, n in t.items()) + ".\n"
    out += f"\nAlertas de vendas: {av['cod_ibge'].nunique():,} municípios com ao menos um alerta.".replace(",", ".") + " São candidatos a investigação, não irregularidades comprovadas.\n"
    return out


def secao_previsao(p: pd.DataFrame, nac: pd.DataFrame) -> str:
    linhas = []
    for prod in p["produto"].unique():
        d = p[p["produto"] == prod].sort_values("semana")
        ult = nac[(nac["produto"] == prod) & nac["preco"].notna()].sort_values("semana")
        fim = d.iloc[-1]
        base = ult["preco"].iloc[-1] if len(ult) else float("nan")
        linhas.append([NOMES.get(prod, prod), fim["modelo"], brl(base), str(pd.Timestamp(fim["semana"]).date()),
                       f"{brl(fim['previsto'])} ({brl(fim['inferior'])} a {brl(fim['superior'])})"])
    return "A previsão termina na última semana observada em comum entre os produtos, por isso os preços-base podem ter datas diferentes.\n\n" + tabela_md(pd.DataFrame(linhas, columns=["Produto", "Modelo", "Último preço", "Semana prevista", "Previsto (faixa)"])) + \
        "\nA faixa expressa incerteza estatística; choques de política, câmbio e petróleo não são previsíveis.\n"


def secao_segmentos(s: pd.DataFrame) -> str:
    t = s.groupby("nome_grupo").agg(m=("cod_ibge", "nunique"), pop=("populacao", "sum")).sort_values("m", ascending=False)
    return "Só municípios com dados suficientes entram (a soma não é a população do país).\n\n" + tabela_md(pd.DataFrame({"Grupo": t.index, "Municípios": t["m"].values, "População": [f"{x:,.0f}".replace(",", ".") for x in t["pop"]]}))


def montar(d: dict[str, pd.DataFrame], meta: dict) -> str:
    return f"""# Fuel Intelligence: relatório executivo

_Dados públicos reais (ANP, IBGE, Banco Central, CONFAZ). Preços até a semana de {meta.get('preco_ultima_semana', 'n/d')}. Gerado automaticamente a partir dos dados do painel._

## 1. Preços ao consumidor
{secao_precos(d['preco_nacional_semanal'])}
Preço nacional é média das UFs ponderada pelo nº de postos, não estatística oficial da ANP. Semanas com cobertura insuficiente ficam em branco.

## 2. Diferença entre estados
{secao_ufs(d['preco_semanal_uf'])}
## 3. Vendas por produto
{secao_consumo(d['consumo_uf_mensal'])}
## 4. Anomalias
{secao_anomalias(d['alertas_preco_agregado'], d['alertas_vendas_municipio'])}
## 5. Previsão de 12 semanas
{secao_previsao(d['previsao_12_semanas'], d['preco_nacional_semanal'])}
## 6. Perfis de município (K-means, 4 grupos)
{secao_segmentos(d['segmentos_municipios'])}
## Limitações
- A ANP pesquisa uma amostra de municípios por semana; não há coleta de 24/08 a 12/10 de 2020.
- Vendas são das distribuidoras, não o consumo final. Não há análise de margem (preço de compra vazio na fonte).
- ICMS ad rem só a partir de mai/2023; a relação com o preço é descritiva, sem causalidade.
- Alertas e previsões são ferramentas de triagem, não conclusões.
"""
