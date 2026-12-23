"""
Etapa 4, passo 2: anomalias de vendas por município (litros por habitante contra pares).

Roda para dois grupos: OTTO (gasolina C + etanol hidratado) e DIESEL, nos anos com população disponível
(2015+ ; as estimativas do IBGE não têm 2022 e 2023, então esses anos ficam de fora).
'estrutural' = alerta em pelo menos 60% dos anos do município (ex.: sede de distribuidora); 'pontual' = alerta em poucos anos.

Uso:  python scripts/24_anomalias_vendas.py
Saída: reports/anomalias/vendas_alertas.csv e vendas_municipios_estruturais.csv
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pandas as pd

from fuel_intel.database.conexao import conectar
from fuel_intel.ingestion.anp_precos import RAIZ
from fuel_intel.models import anomalias_vendas as av

SAIDA = RAIZ / "reports" / "anomalias"
CASO_TESTE = "1708254"      # Tabocão (TO): visto à mão antes; aqui só conferimos se o método o encontra sozinho
pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 30)


def carregar() -> pd.DataFrame:
    sql = """SELECT v.ano, v.cod_ibge, m.nome, m.uf, p.populacao, v.produto, v.quantidade
             FROM core.fato_venda_municipio v
             JOIN core.dim_municipio m USING (cod_ibge)
             JOIN core.populacao p ON p.cod_ibge = v.cod_ibge AND p.ano = v.ano
             WHERE v.ano >= 2015 AND v.produto IN ('GASOLINA_C', 'ETANOL_HIDRATADO', 'DIESEL')"""
    with conectar() as con:
        cur = con.execute(sql)
        df = pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])
        postos = pd.DataFrame(con.execute("SELECT cod_ibge, COUNT(*) FROM core.cadastro_posto GROUP BY cod_ibge").fetchall(),
                              columns=["cod_ibge", "n_postos"])
    df["quantidade"] = df["quantidade"].astype(float)
    larg = df.pivot_table(index=["ano", "cod_ibge", "nome", "uf", "populacao"], columns="produto", values="quantidade").reset_index()
    larg["OTTO"] = larg["GASOLINA_C"] + (larg["ETANOL_HIDRATADO"].fillna(0) if "ETANOL_HIDRATADO" in larg else 0)     # exige gasolina presente
    longo = larg.melt(id_vars=["ano", "cod_ibge", "nome", "uf", "populacao"], value_vars=["OTTO", "DIESEL"],
                      var_name="grupo", value_name="litros").dropna(subset=["litros"])
    return longo.merge(postos, on="cod_ibge", how="left").fillna({"n_postos": 0})


def main() -> None:
    df = carregar()
    print(f"{len(df):,} linhas município x ano x grupo | anos: {sorted(df['ano'].unique())}")
    d = av.detectar(df)
    pers = av.persistencia(d)
    d = d.merge(pers, on=["cod_ibge", "grupo"])
    al = d[d["alerta"]]
    print(f"Alertas: {len(al):,} de {len(d):,} ({100 * len(al) / len(d):.2f}%) | municípios distintos: {al['cod_ibge'].nunique()}")
    print(al.groupby(["grupo", "tipo"]).agg(linhas=("alerta", "size"), municipios=("cod_ibge", "nunique")).to_string())
    print("\nPor faixa de população:", al["faixa"].value_counts().to_dict())
    print("Acima do esperado:", int((al["razao"] > 1).sum()), "| abaixo:", int((al["razao"] < 1).sum()))
    print(f"Com 0 postos no cadastro: {int((al['n_postos'] == 0).sum())} das linhas de alerta")

    SAIDA.mkdir(parents=True, exist_ok=True)
    cols = ["ano", "grupo", "cod_ibge", "nome", "uf", "populacao", "faixa", "litros", "l_hab", "esperado_l_hab", "razao", "z",
            "nivel_pares", "n_postos", "anos_analisados", "anos_com_alerta", "tipo"]
    out = al[cols].sort_values("z", key=lambda s: -s.abs()).round(3)
    out.to_csv(SAIDA / "vendas_alertas.csv", index=False, encoding="utf-8-sig")
    est = pers[pers["tipo"] == "estrutural"].merge(d[["cod_ibge", "nome", "uf", "n_postos"]].drop_duplicates("cod_ibge"), on="cod_ibge")
    est.round(2).to_csv(SAIDA / "vendas_municipios_estruturais.csv", index=False, encoding="utf-8-sig")

    print("\n=== 25 maiores alertas (|z|) ===")
    print(out.head(25).drop(columns=["nivel_pares", "anos_analisados"]).to_string(index=False))
    print(f"\n=== Municípios estruturais (alerta em >= 60% dos anos): {len(est)} ===")
    print(est.sort_values("razao_mediana", ascending=False).head(15).round(2).to_string(index=False))

    print(f"\n=== Caso de teste (Tabocão {CASO_TESTE}) ===")
    t = d[d["cod_ibge"] == CASO_TESTE]
    print(t[["ano", "grupo", "populacao", "litros", "l_hab", "esperado_l_hab", "razao", "z", "alerta", "tipo"]].round(2).to_string(index=False)
          if len(t) else "Sem linhas com população para esse município.")


if __name__ == "__main__":
    main()
