"""
Etapa 2, passo 1 — Leitor unificado dos preços da ANP.

Entrada:  data/raw/anp/precos/semestral/*.csv|*.zip  e  data/raw/anp/precos/mensal/*.csv
Saída:    data/interim/precos/<arquivo>.parquet  (um Parquet por arquivo de origem)
          reports/qualidade_precos.csv           (o que entrou, o que saiu e por quê)

Por que um Parquet por arquivo, e não uma tabela gigante?
Os ~7 milhões de linhas, lidos todos de uma vez como texto, passariam de vários GB de memória.
Processando arquivo por arquivo, o pico de memória é o de um semestre (~500 mil linhas).
O Parquet guarda os tipos (data, número, categoria) e é ~10x menor que o CSV.

Regra de ouro desta etapa: nenhuma linha some em silêncio.
Toda exclusão é contada no relatório de qualidade, com o motivo.
"""

from __future__ import annotations

import io
import logging
import unicodedata
import zipfile
from pathlib import Path

import pandas as pd

from fuel_intel.ingestion.anp_precos import RAIZ

log = logging.getLogger(__name__)

ENTRADAS = [
    RAIZ / "data" / "raw" / "anp" / "precos" / "semestral",
    RAIZ / "data" / "raw" / "anp" / "precos" / "glp",
    RAIZ / "data" / "raw" / "anp" / "precos" / "mensal",
]
SAIDA = RAIZ / "data" / "interim" / "precos"
RELATORIO = RAIZ / "reports" / "qualidade_precos.csv"

# Nome original (normalizado) -> nome padronizado no projeto (snake_case, sem acento).
COLUNAS = {
    "regiao - sigla": "regiao",
    "estado - sigla": "uf",
    "municipio": "municipio",
    "revenda": "revenda",
    "cnpj da revenda": "cnpj",
    "nome da rua": "logradouro",
    "numero rua": "numero",
    "complemento": "complemento",
    "bairro": "bairro",
    "cep": "cep",
    "produto": "produto_original",
    "data da coleta": "data_coleta",
    "valor de venda": "valor_venda",
    "valor de compra": "valor_compra",
    "unidade de medida": "unidade_original",
    "bandeira": "bandeira",
}

# Produto como vem da ANP -> código padronizado. O que não estiver aqui é mantido e aparece no relatório.
PRODUTOS = {
    "GASOLINA": "GASOLINA_C",
    "GASOLINA ADITIVADA": "GASOLINA_C_ADITIVADA",
    "ETANOL": "ETANOL_HIDRATADO",
    "DIESEL": "DIESEL_S500",
    "DIESEL S500": "DIESEL_S500",
    "DIESEL S10": "DIESEL_S10",
    "DIESEL S50": "DIESEL_S50",
    "GNV": "GNV",
    "GLP": "GLP_P13",
}

# Faixas de plausibilidade por unidade, só para SINALIZAR (não excluir).
# Valores fora disso vão para o relatório e serão estudados no módulo de anomalias.
FAIXA_PLAUSIVEL = {"R$/L": (1.0, 15.0), "R$/m3": (1.0, 15.0), "R$/13kg": (30.0, 250.0)}


def sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()


def ler_bruto(arquivo: Path) -> tuple[pd.DataFrame, str]:
    """Lê o CSV (de dentro do .zip, se for o caso) como texto puro. Devolve o DataFrame e a codificação."""
    if arquivo.suffix == ".zip":
        with zipfile.ZipFile(arquivo) as z:
            csvs = [n for n in z.namelist() if n.lower().endswith(".csv")]
            conteudo = z.read(csvs[0])
    else:
        conteudo = arquivo.read_bytes()
    try:
        conteudo.decode("utf-8")
        cod = "utf-8"
    except UnicodeDecodeError:
        cod = "latin-1"
    # dtype=str: nada de o pandas "adivinhar" tipos. CNPJ e CEP perderiam zeros à esquerda.
    df = pd.read_csv(io.BytesIO(conteudo), sep=";", encoding=cod, dtype=str, keep_default_na=False)
    return df, cod


def padronizar(df: pd.DataFrame) -> pd.DataFrame:
    """Renomeia colunas, limpa textos e converte tipos. Não exclui linhas."""
    df = df.rename(columns=lambda c: COLUNAS.get(sem_acento(c).strip().lower(), c))
    # Se algum arquivo antigo não tiver uma coluna, ela é criada vazia (e o relatório mostra).
    for col in COLUNAS.values():
        if col not in df.columns:
            df[col] = ""

    # Textos: sem espaços nas pontas; vazio vira ausente (NA), que é diferente de texto vazio.
    for col in df.columns:
        df[col] = df[col].str.strip().replace("", pd.NA)

    # CNPJ e CEP: só dígitos, com zeros à esquerda. "12.486.809/0004-05" -> "12486809000405".
    df["cnpj"] = df["cnpj"].str.replace(r"\D", "", regex=True).str.zfill(14)
    df["cep"] = df["cep"].str.replace(r"\D", "", regex=True).str.zfill(8)

    # Texto de comparação: maiúsculo e sem acento ("São Paulo" e "SAO PAULO" viram a mesma chave).
    df["municipio"] = df["municipio"].str.upper()
    df["municipio_chave"] = df["municipio"].map(lambda m: sem_acento(m) if isinstance(m, str) else m)
    df["uf"] = df["uf"].str.upper()
    df["bandeira"] = df["bandeira"].str.upper()

    # Números: vírgula decimal brasileira -> ponto. errors="coerce" transforma lixo em NaN (contado depois).
    for col in ("valor_venda", "valor_compra"):
        df[col] = pd.to_numeric(df[col].str.replace(",", ".", regex=False), errors="coerce")

    df["data_coleta"] = pd.to_datetime(df["data_coleta"], format="%d/%m/%Y", errors="coerce")
    # Semana de referência (segunda-feira), para agregações semanais na análise.
    df["semana"] = df["data_coleta"] - pd.to_timedelta(df["data_coleta"].dt.dayofweek, unit="D")

    df["produto"] = df["produto_original"].str.upper().map(PRODUTOS).fillna(df["produto_original"])
    unidade = df["unidade_original"].str.replace(" ", "", regex=False).str.lower()
    df["unidade"] = unidade.map({"r$/litro": "R$/L", "r$/m³": "R$/m3", "r$/m3": "R$/m3", "r$/13kg": "R$/13kg"}).fillna(
        df["unidade_original"]
    )
    return df


def limpar(df: pd.DataFrame, arquivo: Path, cod: str) -> tuple[pd.DataFrame, dict]:
    """Exclui só o que não pode ser usado, contando cada motivo."""
    qualidade = {"arquivo": arquivo.name, "codificacao": cod, "linhas_lidas": len(df)}

    sem_preco = df["valor_venda"].isna()
    sem_data = df["data_coleta"].isna()
    qualidade["excluidas_sem_preco"] = int(sem_preco.sum())
    qualidade["excluidas_data_invalida"] = int((sem_data & ~sem_preco).sum())
    df = df[~sem_preco & ~sem_data]

    antes = len(df)
    df = df.drop_duplicates(subset=["cnpj", "produto", "data_coleta", "valor_venda"])
    qualidade["excluidas_duplicadas"] = antes - len(df)

    # Sinalizações (as linhas FICAM na base):
    conhecidos = set(PRODUTOS.values())
    qualidade["produtos_nao_mapeados"] = ", ".join(sorted(set(df["produto"].dropna()) - conhecidos)) or "-"
    qualidade["sinalizadas_preco_implausivel"] = int(_fora_da_faixa(df).sum())
    qualidade["valor_compra_preenchido_%"] = round(100 * df["valor_compra"].notna().mean(), 1) if len(df) else 0.0
    qualidade["data_min"] = df["data_coleta"].min().date() if len(df) else None
    qualidade["data_max"] = df["data_coleta"].max().date() if len(df) else None
    qualidade["linhas_finais"] = len(df)
    return df, qualidade


def _fora_da_faixa(df: pd.DataFrame) -> pd.Series:
    """
    Marca preços fora da faixa plausível da sua unidade.
    Vetorizado: compara colunas inteiras de uma vez, em vez de linha a linha (dezenas de vezes mais rápido).
    """
    fora = pd.Series(False, index=df.index)
    for unidade, (minimo, maximo) in FAIXA_PLAUSIVEL.items():
        m = df["unidade"] == unidade
        fora |= m & ~df["valor_venda"].between(minimo, maximo)
    return fora


def gravar(df: pd.DataFrame, arquivo: Path) -> Path:
    """Grava em Parquet com tipos enxutos: textos repetitivos viram 'category' (economiza memória e disco)."""
    for col in ("regiao", "uf", "municipio", "municipio_chave", "produto", "produto_original",
                "unidade", "unidade_original", "bandeira"):
        df[col] = df[col].astype("category")
    df["arquivo_origem"] = arquivo.name
    destino = SAIDA / f"{arquivo.stem}.parquet"
    destino.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(destino, index=False)
    return destino


def listar_arquivos() -> list[Path]:
    arquivos = []
    for pasta in ENTRADAS:
        arquivos += sorted(a for a in pasta.glob("*") if a.suffix in (".csv", ".zip"))
    return arquivos


def executar() -> pd.DataFrame:
    relatorio = []
    for arquivo in listar_arquivos():
        log.info("Processando %s", arquivo.name)
        df, cod = ler_bruto(arquivo)
        df = padronizar(df)
        df, qualidade = limpar(df, arquivo, cod)
        gravar(df, arquivo)
        relatorio.append(qualidade)
        log.info("  %d -> %d linhas", qualidade["linhas_lidas"], qualidade["linhas_finais"])

    rel = pd.DataFrame(relatorio)
    RELATORIO.parent.mkdir(parents=True, exist_ok=True)
    rel.to_csv(RELATORIO, index=False, encoding="utf-8")
    return rel
