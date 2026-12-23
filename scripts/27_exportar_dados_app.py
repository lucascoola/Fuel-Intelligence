"""
Etapa 5, passo 1: exporta do banco as tabelas AGREGADAS que o painel usa, em Parquet, para a pasta app/data/.

Por que: o painel lê só esses arquivos. Assim roda em qualquer máquina, sem PostgreSQL, e pode ser publicado online.
São tabelas pequenas (dezenas de milhares de linhas). Nenhum dado de posto individual entra aqui.

Uso:  python scripts/27_exportar_dados_app.py
"""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pandas as pd

from fuel_intel.database.conexao import conectar
from fuel_intel.ingestion.anp_precos import RAIZ
from fuel_intel.processing.cobertura import preco_nacional

SAIDA = RAIZ / "app" / "data"
PRODUTOS = ["GASOLINA_C", "ETANOL_HIDRATADO", "DIESEL_S10"]


def consulta(sql: str, params=None) -> pd.DataFrame:
    with conectar() as con:
        cur = con.execute(sql, params)
        return pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])


def gravar(df: pd.DataFrame, nome: str) -> None:
    df.to_parquet(SAIDA / f"{nome}.parquet", index=False)
    print(f"  {nome}.parquet: {len(df):,} linhas, {(SAIDA / f'{nome}.parquet').stat().st_size / 1e6:.2f} MB")


def exportar_consumo() -> None:
    """Consumo (vendas ANP) de todos os produtos: UF por mês, população por UF e ano, e municípios no último ano."""
    v = consulta("SELECT ano, mes, uf, produto, volume_m3 FROM core.fato_venda_uf_mes")
    v["volume_m3"] = v["volume_m3"].astype(float)
    gravar(v, "consumo_uf_mensal")
    pop = consulta("""SELECT m.uf, p.ano, SUM(p.populacao)::bigint AS populacao FROM core.populacao p
                      JOIN core.dim_municipio m USING (cod_ibge) GROUP BY m.uf, p.ano""")
    gravar(pop, "populacao_uf_ano")
    ano = int(consulta("SELECT MAX(ano) AS a FROM core.fato_venda_municipio WHERE produto = 'GASOLINA_C'")["a"].iloc[0])
    mun = consulta("""SELECT v.cod_ibge, m.nome, m.uf, v.produto, v.unidade, v.quantidade, p.populacao
                      FROM core.fato_venda_municipio v JOIN core.dim_municipio m USING (cod_ibge)
                      LEFT JOIN core.populacao p ON p.cod_ibge = v.cod_ibge AND p.ano = v.ano WHERE v.ano = %s""", (ano,))
    mun["quantidade"] = mun["quantidade"].astype(float)
    mun["ano"] = ano
    gravar(mun, "consumo_municipio_ultimo_ano")


def exportar_resultados() -> None:
    """Resultados das etapas 3 e 4 (se os arquivos existirem): malha simplificada, segmentos, previsão e alertas AGREGADOS."""
    rel = RAIZ / "reports"
    malha = RAIZ / "data" / "raw" / "ibge" / "malha_municipios_br.geojson"
    if malha.exists():
        import geopandas as gpd
        g = gpd.read_file(malha)
        col = next(c for c in ("codarea", "CD_MUN", "codigo") if c in g.columns)
        g = g.rename(columns={col: "cod_ibge"})[["cod_ibge", "geometry"]]
        g["cod_ibge"] = g["cod_ibge"].astype(str).str.zfill(7)
        g["geometry"] = g.geometry.simplify(0.01, preserve_topology=True)       # ~1 km: suficiente para mapa nacional
        destino = SAIDA / "malha.geojson"
        g.to_file(destino, driver="GeoJSON", COORDINATE_PRECISION=3)
        print(f"  malha.geojson: {len(g)} polígonos, {destino.stat().st_size / 1e6:.2f} MB")
    else:
        print("  AVISO: malha do IBGE não encontrada; a página de mapas ficará sem polígonos.")

    seg = rel / "segmentacao"
    if (seg / "municipios_grupos.csv").exists():
        gravar(pd.read_csv(seg / "municipios_grupos.csv", dtype={"cod_ibge": str}), "segmentos_municipios")
        gravar(pd.read_csv(seg / "perfil_grupos.csv"), "segmentos_perfil")
    prev = rel / "previsao"
    if (prev / "previsao_12_semanas.csv").exists():
        gravar(pd.read_csv(prev / "previsao_12_semanas.csv", parse_dates=["semana"]), "previsao_12_semanas")
        gravar(pd.read_csv(prev / "metricas_walk_forward.csv"), "previsao_metricas")

    an = rel / "anomalias"
    partes = []
    for p in PRODUTOS:
        f = an / f"alertas_{p.lower()}.csv"
        if f.exists():
            a = pd.read_csv(f, parse_dates=["data_coleta"], dtype={"cnpj": str})
            # AGREGADO: o CNPJ não sai daqui. Só contagens por produto, UF, mês, nível e motivo.
            a["ano_mes"] = a["data_coleta"].dt.to_period("M").dt.to_timestamp()
            partes.append(a.groupby(["uf", "ano_mes", "nivel", "motivo"]).size().rename("alertas").reset_index().assign(produto=p))
    if partes:
        gravar(pd.concat(partes), "alertas_preco_agregado")
    if (an / "vendas_alertas.csv").exists():
        v = pd.read_csv(an / "vendas_alertas.csv", dtype={"cod_ibge": str})
        gravar(v.drop(columns=[c for c in ("nivel_pares",) if c in v.columns]), "alertas_vendas_municipio")   # município não é indivíduo


def main() -> None:
    SAIDA.mkdir(parents=True, exist_ok=True)

    # Todos os produtos da pesquisa de preços (combustíveis líquidos, GNV e GLP), cada um na sua unidade
    uf = consulta("""SELECT uf, regiao, produto, unidade, semana, n_postos, preco_medio, preco_mediano
                     FROM marts.preco_semanal_uf ORDER BY produto, uf, semana""")
    uf["semana"] = pd.to_datetime(uf["semana"])
    for c in ("preco_medio", "preco_mediano"):
        uf[c] = uf[c].astype(float)
    uf["n_postos"] = uf["n_postos"].astype(int)
    gravar(uf, "preco_semanal_uf")

    # Preço nacional = média das UFs ponderada pelo nº de postos (Derivado). Semana de cobertura baixa vira NaN.
    nac = preco_nacional(uf)
    ruins = nac[~nac["cobertura_ok"]]
    print(f"  Semanas com cobertura insuficiente: {len(ruins)}. Exemplos: " + ", ".join(f"{r.produto} {r.semana:%Y-%m-%d} ({r.ufs_elegiveis} UFs)" for r in ruins.head(8).itertuples()))
    gravar(nac, "preco_nacional_semanal")

    icms = consulta("SELECT produto, unidade, valor, vigencia_inicio, norma, fonte_url, tipo_dado, observacao FROM core.icms_ad_rem ORDER BY produto, vigencia_inicio")
    icms["valor"] = icms["valor"].astype(float)
    icms["vigencia_inicio"] = pd.to_datetime(icms["vigencia_inicio"])
    gravar(icms, "icms_ad_rem")

    mun = consulta("SELECT * FROM marts.mercado_municipio")
    for c in mun.columns:
        if c not in ("cod_ibge", "nome", "uf", "regiao", "tem_pesquisa_precos"):
            mun[c] = pd.to_numeric(mun[c], errors="coerce")
    gravar(mun, "mercado_municipio")

    exportar_consumo()
    exportar_resultados()

    meta = {"gerado_em": datetime.now().strftime("%Y-%m-%d %H:%M"), "preco_ultima_semana": str(uf["semana"].max().date()),
            "preco_primeira_semana": str(uf["semana"].min().date()), "municipios": int(len(mun)),
            "ano_populacao": int(mun["ano_pop"].dropna().iloc[0]), "ano_vendas": int(mun["ano_vendas"].dropna().iloc[0])}
    (SAIDA / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print("  meta.json:", meta)


if __name__ == "__main__":
    main()
