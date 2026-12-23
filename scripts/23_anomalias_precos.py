"""
Etapa 4, passo 1: anomalias de preço por posto e semana (regra robusta + Isolation Forest).

Para cada produto (gasolina C, etanol hidratado, diesel S10):
  1. lê os preços do banco (exclui os marcados como implausíveis);
  2. calcula desvio contra município/UF na mesma semana, z-score robusto e variação sobre o preço anterior do posto;
  3. marca alertas: 'confirmado' (regra E modelo), 'so_regra', 'so_modelo';
  4. roda um teste SIMULADO de sensibilidade (preços alterados de propósito, rotulado como Simulado);
  5. grava os alertas em reports/anomalias/ e imprime resumo e exemplos.

Os alertas são CANDIDATOS a investigação, não erros confirmados.

Uso:  python scripts/23_anomalias_precos.py [PRODUTO ...]     (padrão: os três; leva alguns minutos por produto)
      pip install scikit-learn
"""
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pandas as pd

from fuel_intel.database.conexao import conectar
from fuel_intel.ingestion.anp_precos import RAIZ
from fuel_intel.models import anomalias_preco as ap

PRODUTOS = ["GASOLINA_C", "ETANOL_HIDRATADO", "DIESEL_S10"]
SAIDA = RAIZ / "reports" / "anomalias"
pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 30)


def ler_precos(produto: str) -> pd.DataFrame:
    """COPY do PostgreSQL direto para CSV em memória: bem mais rápido e leve que fetchall em milhões de linhas."""
    sql = f"""COPY (SELECT p.cnpj, p.cod_ibge, m.uf, p.semana, p.data_coleta, p.valor_venda
                    FROM core.fato_preco p JOIN core.dim_municipio m USING (cod_ibge)
                    WHERE p.produto = '{produto}' AND NOT p.preco_implausivel) TO STDOUT WITH CSV HEADER"""
    buf = io.StringIO()
    with conectar() as con, con.cursor() as cur, cur.copy(sql) as copia:
        for bloco in copia:
            buf.write(bytes(bloco).decode("utf-8"))
    buf.seek(0)
    df = pd.read_csv(buf, dtype={"cnpj": str, "cod_ibge": str}, parse_dates=["semana", "data_coleta"])
    df["valor_venda"] = df["valor_venda"].astype(float)
    return df


def analisar(produto: str) -> pd.DataFrame:
    print(f"\n==================== {produto} ====================")
    df = ap.calcular_variaveis(ler_precos(produto))
    print(f"{len(df):,} observações | referência: município {100 * (df['nivel_ref'] == 'municipio').mean():.1f}%, UF {100 * (df['nivel_ref'] == 'uf').mean():.1f}%")
    modelo = ap.treinar_modelo(df)
    df = ap.marcar(df, modelo)

    resumo = df[df["nivel"] != ""].groupby("nivel").size()
    print("Alertas por nível:", resumo.to_dict(), f"| {100 * (df['nivel'] != '').mean():.2f}% das observações")
    por_ano = df[df["nivel"] != ""].assign(ano=lambda d: d["data_coleta"].dt.year).groupby(["ano", "nivel"]).size().unstack(fill_value=0)
    print("\nAlertas por ano:\n", por_ano.to_string())
    sem = df.assign(alerta=df["nivel"].isin(["confirmado", "so_regra"])).groupby("semana").agg(obs=("alerta", "size"), alertas=("alerta", "sum"))
    sem["pct"] = (100 * sem["alertas"] / sem["obs"]).round(2)
    print("\n10 semanas com mais alertas de regra (% das observações da semana). Choque de mercado = poucas semanas com % alto:")
    print(sem.sort_values("pct", ascending=False).head(10).to_string())
    print(f"Mediana semanal: {sem['pct'].median():.2f}% | semanas acima de 2%: {(sem['pct'] > 2).sum()} de {len(sem)}")
    print("\nMotivos (alertas confirmados e de regra):")
    print(df[df["nivel"].isin(["confirmado", "so_regra"])]["motivo"].value_counts().to_string())

    SAIDA.mkdir(parents=True, exist_ok=True)
    cols = ["data_coleta", "cnpj", "cod_ibge", "uf", "valor_venda", "referencia", "nivel_ref", "desvio", "desvio_habitual",
            "desvio_ajustado", "z_ajustado", "variacao_anterior", "obs_mesmo_preco", "variacao_ref_no_periodo", "nivel", "motivo"]
    alertas = df[df["nivel"] != ""][cols].sort_values("z_ajustado", key=lambda s: -s.abs())
    num = alertas.select_dtypes("number").columns
    alertas[num] = alertas[num].round(4)
    alertas.to_csv(SAIDA / f"alertas_{produto.lower()}.csv", index=False, encoding="utf-8-sig")   # utf-8-sig: o Excel abre os acentos certos
    print(f"\n20 maiores alertas (|z ajustado|):")
    print(alertas.head(20).to_string(index=False))

    pers = ap.postos_persistentes(df)
    pers.round(4).to_csv(SAIDA / f"postos_persistentes_{produto.lower()}.csv", encoding="utf-8-sig")
    print(f"\nPostos persistentemente fora do padrão dos vizinhos (posição de mercado, NÃO anomalia): {len(pers)} de {df['cnpj'].nunique():,} "
          f"({(pers['desvio_habitual'] > 0).sum()} acima, {(pers['desvio_habitual'] < 0).sum()} abaixo)")
    print(pers.head(10).round(3).to_string())

    print("\nTeste SIMULADO de sensibilidade (preços alterados de propósito; NÃO é resultado real):")
    print(ap.teste_simulado(df, modelo).to_string(index=False))
    return df.groupby([df["data_coleta"].dt.year.rename("ano"), "nivel"]).size().rename("n").reset_index().assign(produto=produto)


def main() -> None:
    produtos = [p.upper() for p in sys.argv[1:]] or PRODUTOS
    todos = pd.concat([analisar(p) for p in produtos])
    SAIDA.mkdir(parents=True, exist_ok=True)
    todos.to_csv(SAIDA / "resumo_alertas_por_ano.csv", index=False)
    print("\nArquivos em", SAIDA)


if __name__ == "__main__":
    main()
