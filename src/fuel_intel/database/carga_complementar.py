"""
Etapa 2, passo 4 — Carga das demais tabelas do schema core:
cadastro de postos, vendas (município/ano e UF/mês), população, PIB, séries do BCB e ICMS ad rem.

Regras:
- toda tabela com município só aceita códigos que existem em core.dim_municipio;
  o que sobrar é CONTADO e mostrado no resumo (nada some em silêncio);
- os textos são normalizados como nos preços (sem acento nos nomes de coluna, espaços cortados).
"""

from __future__ import annotations

import html
import io
import json
import logging
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

import pandas as pd

from fuel_intel.database.carga import SQL, copiar, rodar_sql
from fuel_intel.database.conexao import conectar
from fuel_intel.ingestion.anp_precos import RAIZ
from fuel_intel.processing.municipios import SAIDA_DEPARA, SAIDA_DIM, chave
from fuel_intel.processing.precos import sem_acento

log = logging.getLogger(__name__)
RAW = RAIZ / "data" / "raw"

MESES = {m: i for i, m in enumerate(["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"], 1)}
UFS = {
    "ACRE": "AC", "ALAGOAS": "AL", "AMAPA": "AP", "AMAZONAS": "AM", "BAHIA": "BA", "CEARA": "CE",
    "DISTRITO FEDERAL": "DF", "ESPIRITO SANTO": "ES", "GOIAS": "GO", "MARANHAO": "MA", "MATO GROSSO": "MT",
    "MATO GROSSO DO SUL": "MS", "MINAS GERAIS": "MG", "PARA": "PA", "PARAIBA": "PB", "PARANA": "PR",
    "PERNAMBUCO": "PE", "PIAUI": "PI", "RIO DE JANEIRO": "RJ", "RIO GRANDE DO NORTE": "RN",
    "RIO GRANDE DO SUL": "RS", "RONDONIA": "RO", "RORAIMA": "RR", "SANTA CATARINA": "SC",
    "SAO PAULO": "SP", "SERGIPE": "SE", "TOCANTINS": "TO",
}
PRODUTOS_VENDA_MUN = {"gasolina-c": "GASOLINA_C", "etanol-hidratado": "ETANOL_HIDRATADO", "oleo-diesel": "DIESEL"}


def ler_csv(arquivo: Path) -> pd.DataFrame:
    """CSV da ANP como texto, com nomes de coluna normalizados ('CÓDIGO IBGE' -> 'codigo ibge') e valores sem espaços nas pontas."""
    conteudo = arquivo.read_bytes()
    try:
        texto = conteudo.decode("utf-8")
    except UnicodeDecodeError:
        texto = conteudo.decode("latin-1")
    df = pd.read_csv(io.StringIO(texto), sep=";", dtype=str, keep_default_na=False)
    df.columns = [sem_acento(c).strip().lower() for c in df.columns]
    return df.apply(lambda s: s.str.strip())


def numero(serie: pd.Series) -> pd.Series:
    """'7578,939' -> 7578.939. Valores inválidos viram NaN."""
    return pd.to_numeric(serie.str.replace(",", ".", regex=False), errors="coerce")


def so_digitos(serie: pd.Series, tamanho: int) -> pd.Series:
    return serie.str.replace(r"\D", "", regex=True).str.zfill(tamanho)


def cadastro_postos(validos: set[str]) -> pd.DataFrame:
    arquivo = sorted((RAW / "anp" / "postos").glob("postos_*.csv"))[-1]
    df = ler_csv(arquivo)
    df["uf"] = df["uf"].str.upper()
    df["municipio"] = df["municipio"].str.upper()
    df["razaosocial"] = df["razaosocial"].map(html.unescape)  # "&amp;" -> "&"

    mapa = pd.read_parquet(SAIDA_DEPARA)
    mapa = mapa[(mapa["fonte"] == "anp_postos") & (mapa["metodo"] != "nao_casado")][["uf", "municipio", "cod_ibge"]].drop_duplicates()
    df = df.merge(mapa, on=["uf", "municipio"], how="left")

    df = df.drop_duplicates("codigoisimp")
    df["cnpj"] = so_digitos(df["cnpj"], 14)
    df["cep"] = so_digitos(df["cep"], 8)
    for col in ("datapublicacao", "datavinculacao"):
        df[col] = pd.to_datetime(df[col], format="%d/%m/%Y", errors="coerce")
    df["cod_ibge"] = df["cod_ibge"].where(df["cod_ibge"].isin(validos))
    return df.rename(columns={"codigoisimp": "codigo_isimp", "razaosocial": "razao_social",
                              "datapublicacao": "data_publicacao", "datavinculacao": "data_vinculacao"})[
        ["codigo_isimp", "autorizacao", "cnpj", "razao_social", "cod_ibge", "uf", "bairro", "cep",
         "bandeira", "data_publicacao", "data_vinculacao"]]


@lru_cache(maxsize=None)
def nomes_parecidos(a: str, o: str) -> bool:
    """
    O nome do arquivo (a) e o nome oficial (o), ambos na forma de chave (sem acento, só letras e números),
    são do mesmo município? Aceita grafias antigas ("PARATI" x "Paraty"), nomes truncados e nomes
    que mudaram ("SAO VALERIO DA NATIVIDADE" x "São Valério").
    """
    if not a or not o:
        return False
    if a == o:
        return True
    if min(len(a), len(o)) >= 10 and (o.startswith(a) or a.startswith(o)):
        return True
    # Nome que ganhou ou perdeu um complemento ("TABOCAO" x "FORTALEZA DO TABOCAO", "EMBU" x "EMBU DAS ARTES",
    # "SAO LUIZ" x "SAO LUIZ DO ANAUA"). A UF já é conferida fora daqui, então o risco de confundir é baixo.
    curto, longo = sorted((a, o), key=len)
    if len(curto) >= 4 and curto in longo:
        return True
    return SequenceMatcher(None, a, o).ratio() >= 0.8


def resolver_codigos(df: pd.DataFrame, dim: pd.DataFrame) -> pd.DataFrame:
    """
    Descobre o código IBGE oficial de cada linha de vendas. Acrescenta 'cod_oficial' e 'metodo'.

    Os arquivos da ANP de 1992 a 1999 usam códigos que não são os de hoje. Em parte dos casos só o 7º dígito
    (verificador) muda; em outros (ex.: estados reorganizados, como Tocantins) o código é outro. Um código
    sozinho, então, não é de confiança. Por isso o NOME e a UF funcionam como conferência em TODAS as etapas,
    nesta ordem de preferência:
      1. 'exato'    : o código existe no IBGE E o nome e a UF batem;
      2. 'nome_uf'  : UF + nome do arquivo identificam um único município oficial (código do arquivo é ignorado);
      3. 'prefixo6' : os 6 primeiros dígitos do código levam a um município cujo nome e UF batem;
      4. 'ambiguo'  : o código existe, mas nome ou UF não batem e nenhuma outra regra resolveu: NÃO usamos,
                      porque pode ser outro município;
      5. 'nao_resolvido': nada serviu.
    Só os métodos 1 a 3 entram no banco.
    """
    validos = set(dim["cod_ibge"])
    uf_de = dim.set_index("cod_ibge")["uf"]
    nome_de = dim.set_index("cod_ibge")["chave"]
    por_prefixo = dim.assign(p=dim["cod_ibge"].str[:6]).drop_duplicates("p", keep=False).set_index("p")["cod_ibge"]
    unicos = dim[~dim.duplicated(["uf", "chave"], keep=False)]
    por_nome = {(u, c): cod for u, c, cod in zip(unicos["uf"], unicos["chave"], unicos["cod_ibge"])}

    out = df.copy()
    uf_arq = out["uf"].str.upper()
    nome_arq = out["municipio"].map(chave)

    def confere(cod: pd.Series) -> pd.Series:
        """O município de código 'cod' tem a mesma UF e um nome parecido com o do arquivo?"""
        ufs, nomes = cod.map(uf_de), cod.map(nome_de)
        return pd.Series([isinstance(c, str) and u == ua and nomes_parecidos(n, o)
                          for c, u, ua, n, o in zip(cod, ufs, uf_arq, nome_arq, nomes)], index=cod.index)

    original = out["codigo ibge"]
    exato = original.where(original.isin(validos))
    exato_ok = exato.notna() & confere(exato.fillna(""))
    via_nome = pd.Series([por_nome.get((u, c)) for u, c in zip(uf_arq, nome_arq)], index=out.index)
    via_prefixo = original.str[:6].map(por_prefixo)
    prefixo_ok = via_prefixo.notna() & confere(via_prefixo.fillna(""))

    out["cod_oficial"] = None
    out["metodo"] = "nao_resolvido"
    out.loc[exato.notna(), "metodo"] = "ambiguo"
    for metodo, cod, ok in (("prefixo6", via_prefixo, prefixo_ok), ("nome_uf", via_nome, via_nome.notna()),
                            ("exato", exato, exato_ok)):  # a última atribuição vence: exato > nome_uf > prefixo6
        out.loc[ok, "cod_oficial"] = cod[ok]
        out.loc[ok, "metodo"] = metodo
    return out


def vendas_municipio(dim: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    partes, metodos, copias = [], pd.Series(dtype=int), 0
    for arquivo in sorted((RAW / "anp" / "vendas" / "municipio_anual").glob("*.csv")):
        bruto = ler_csv(arquivo)
        # A ANP publicou o bloco de 1990-91 duas vezes no mesmo arquivo (linhas idênticas, ex.: linhas 2 e 39018 do
        # etanol). Cópia exata não é informação nova: mantém uma. Linhas com a mesma chave e valores DIFERENTES
        # continuam sendo tratadas mais abaixo.
        sem_copias = bruto.drop_duplicates()
        copias += len(bruto) - len(sem_copias)
        df = resolver_codigos(sem_copias.reset_index(drop=True), dim)
        metodos = metodos.add(df["metodo"].value_counts(), fill_value=0)
        if "glp" in arquivo.name:
            medidas = {"p13": ("GLP_P13", "kg"), "outros": ("GLP_OUTROS", "kg")}
        else:
            produto = next(p for chave_, p in PRODUTOS_VENDA_MUN.items() if chave_ in arquivo.name)
            medidas = {"vendas": (produto, "L")}
        for coluna, (produto, unidade) in medidas.items():
            d = pd.DataFrame({"ano": pd.to_numeric(df["ano"], errors="coerce"), "cod_ibge": df["cod_oficial"],
                              "produto": produto, "unidade": unidade, "quantidade": numero(df[coluna])})
            ok = d["cod_ibge"].notna() & d["ano"].notna()
            partes.append(d[ok].astype({"ano": int}))
    out = pd.concat(partes, ignore_index=True)

    # Mesma chave (ano, município, produto) duas vezes: dois códigos da fonte viraram o mesmo município.
    # Somar contaria em dobro; escolher uma das linhas seria chute. Descartamos AS DUAS e contamos:
    # um buraco declarado é melhor que um número errado.
    chave_ = ["ano", "cod_ibge", "produto"]
    repetida = out.duplicated(chave_, keep=False)
    stats = {f"vendas_municipio_{m}": int(metodos.get(m, 0)) for m in ("exato", "nome_uf", "prefixo6", "ambiguo", "nao_resolvido")}
    stats["vendas_municipio_copias_exatas_removidas"] = int(copias)
    stats["vendas_municipio_linhas_descartadas_por_chave_repetida"] = int(repetida.sum())
    return out[~repetida].reset_index(drop=True), stats


def vendas_uf_mes() -> tuple[pd.DataFrame, int]:
    arquivo = next((RAW / "anp" / "vendas" / "uf_mensal").glob("*.csv"))
    df = ler_csv(arquivo)
    uf = df["unidade da federacao"].map(lambda x: sem_acento(x).upper()).map(UFS)
    out = pd.DataFrame({"ano": pd.to_numeric(df["ano"], errors="coerce"), "mes": df["mes"].str.upper().map(MESES),
                        "uf": uf, "produto": df["produto"].str.upper(), "volume_m3": numero(df["vendas"])})
    ok = out[["ano", "mes", "uf"]].notna().all(axis=1)
    rejeitadas = int((~ok).sum())
    out = out[ok].astype({"ano": int, "mes": int})
    return out.groupby(["ano", "mes", "uf", "produto"], as_index=False)["volume_m3"].sum(min_count=1), rejeitadas


def sidra(pasta: Path, coluna: str, validos: set[str]) -> pd.DataFrame:
    """Lê os JSON do IBGE (SIDRA): um arquivo por ano, uma série por município."""
    linhas = []
    for arquivo in sorted(pasta.glob("*.json")):
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        for s in dados[0]["resultados"][0]["series"]:
            for ano, valor in s["serie"].items():
                linhas.append((s["localidade"]["id"], int(ano), valor))
    df = pd.DataFrame(linhas, columns=["cod_ibge", "ano", coluna])
    df[coluna] = pd.to_numeric(df[coluna], errors="coerce")  # "..." e "-" (sem dado) viram NaN
    return df[df[coluna].notna() & df["cod_ibge"].isin(validos)]


def series_bcb() -> pd.DataFrame:
    partes = []
    for pasta in sorted(p for p in (RAW / "bcb").iterdir() if p.is_dir()):
        registros = [r for arq in sorted(pasta.glob("*.json")) for r in json.loads(arq.read_text(encoding="utf-8"))]
        d = pd.DataFrame(registros)
        d["data"] = pd.to_datetime(d["data"], format="%d/%m/%Y")
        d["valor"] = pd.to_numeric(d["valor"], errors="coerce")
        d["serie"] = pasta.name
        partes.append(d.dropna(subset=["valor"]).drop_duplicates(["serie", "data"]))
    return pd.concat(partes)[["serie", "data", "valor"]]


def executar() -> dict:
    resumo: dict = {}
    with conectar() as con:
        validos = {r[0] for r in con.execute("SELECT cod_ibge FROM core.dim_municipio").fetchall()}
        rodar_sql(con, SQL / "ddl" / "04_core_complementar.sql")

        cad = cadastro_postos(validos)
        resumo["cadastro_posto"] = len(cad)
        resumo["cadastro_sem_municipio"] = int(cad["cod_ibge"].isna().sum())
        copiar(con, "core.cadastro_posto", cad)

        vm, stats = vendas_municipio(pd.read_parquet(SAIDA_DIM))
        resumo["fato_venda_municipio"] = len(vm)
        resumo.update(stats)
        copiar(con, "core.fato_venda_municipio", vm[["ano", "cod_ibge", "produto", "unidade", "quantidade"]])

        vu, rej = vendas_uf_mes()
        resumo["fato_venda_uf_mes"] = len(vu)
        resumo["vendas_uf_rejeitadas"] = rej
        copiar(con, "core.fato_venda_uf_mes", vu)

        pop = sidra(RAW / "ibge" / "populacao", "populacao", validos).astype({"populacao": "int64"})
        resumo["populacao"] = len(pop)
        copiar(con, "core.populacao", pop[["cod_ibge", "ano", "populacao"]])

        pib = sidra(RAW / "ibge" / "pib", "pib_mil_reais", validos)
        resumo["pib_municipal"] = len(pib)
        copiar(con, "core.pib_municipal", pib[["cod_ibge", "ano", "pib_mil_reais"]])

        bcb = series_bcb()
        resumo["serie_bcb"] = len(bcb)
        copiar(con, "core.serie_bcb", bcb)

        icms = pd.read_csv(RAIZ / "data" / "reference" / "icms_ad_rem.csv")
        resumo["icms_ad_rem"] = len(icms)
        copiar(con, "core.icms_ad_rem", icms[["produto", "unidade", "valor", "vigencia_inicio", "norma", "fonte_url", "tipo_dado", "observacao"]])

        for view in sorted((SQL / "marts").glob("*.sql")):  # idempotente (CREATE OR REPLACE)
            rodar_sql(con, view)
        con.execute("ANALYZE")
    return resumo
