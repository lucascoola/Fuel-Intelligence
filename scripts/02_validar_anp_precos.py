"""
Passo 1.3 (validação) — Confere os arquivos de preços baixados, sem alterá-los.

Para cada arquivo em data/raw/anp/precos/semestral:
- abre o CSV (de dentro do .zip, quando for o caso);
- descobre a codificação (UTF-8 ou Latin-1, comum em arquivos do governo);
- lê as 5 primeiras linhas e verifica se as colunas essenciais existem;
- conta as linhas do arquivo.

Uso:
    python scripts/02_validar_anp_precos.py
"""

import io
import unicodedata
import zipfile
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
PASTA = RAIZ / "data" / "raw" / "anp" / "precos" / "semestral"

# Colunas que o projeto inteiro vai usar (nomes normalizados: sem acento, minúsculas).
ESSENCIAIS = ["estado - sigla", "municipio", "cnpj da revenda", "produto", "data da coleta", "valor de venda"]


def normalizar(texto: str) -> str:
    """'Município ' -> 'municipio': tira acentos, espaços nas pontas e maiúsculas."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sem_acento.strip().lower()


def ler_bytes(arquivo: Path) -> bytes:
    """Devolve o conteúdo do CSV, abrindo o .zip quando necessário."""
    if arquivo.suffix == ".zip":
        with zipfile.ZipFile(arquivo) as z:
            csvs = [n for n in z.namelist() if n.lower().endswith(".csv")]
            if len(csvs) != 1:
                raise ValueError(f"esperava 1 CSV dentro do zip, achei {csvs}")
            return z.read(csvs[0])
    return arquivo.read_bytes()


def detectar_codificacao(conteudo: bytes) -> str:
    try:
        conteudo.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return "latin-1"


def validar(arquivo: Path) -> dict:
    conteudo = ler_bytes(arquivo)
    cod = detectar_codificacao(conteudo)
    amostra = pd.read_csv(io.BytesIO(conteudo), sep=";", encoding=cod, nrows=5, dtype=str)
    colunas = [normalizar(c) for c in amostra.columns]
    faltando = [c for c in ESSENCIAIS if c not in colunas]
    linhas = conteudo.count(b"\n") - 1  # menos o cabeçalho

    # Confere se as datas de coleta caem dentro do semestre que o nome do arquivo promete.
    # Isso pega um arquivo trocado (ex.: baixar o 2º semestre achando que é o 1º).
    col_data = amostra.columns[colunas.index("data da coleta")] if "data da coleta" in colunas else None
    periodo_ok, datas = False, "-"
    if col_data:
        d = pd.read_csv(io.BytesIO(conteudo), sep=";", encoding=cod, usecols=[col_data], dtype=str)[col_data]
        d = pd.to_datetime(d, format="%d/%m/%Y", errors="coerce")
        ano, sem = int(arquivo.stem[3:7]), int(arquivo.stem[8:10])
        inicio = pd.Timestamp(ano, 1 if sem == 1 else 7, 1)
        fim = pd.Timestamp(ano, 6, 30) if sem == 1 else pd.Timestamp(ano, 12, 31)
        datas = f"{d.min():%d/%m/%Y} a {d.max():%d/%m/%Y}"
        periodo_ok = bool(d.min() >= inicio and d.max() <= fim)
    return {
        "arquivo": arquivo.name,
        "mb": round(arquivo.stat().st_size / 1e6, 1),
        "codificacao": cod,
        "colunas": len(colunas),
        "linhas": linhas,
        "faltando": ", ".join(faltando) or "-",
        "datas": datas,
        "ok": not faltando and linhas > 0 and periodo_ok,
    }


def main() -> None:
    arquivos = sorted(PASTA.glob("ca-*.*"))
    arquivos = [a for a in arquivos if not a.name.endswith(".part")]
    # Se o mesmo período existir como .zip e como .csv, valida só o .csv (evita contar em dobro).
    stems_csv = {a.stem for a in arquivos if a.suffix == ".csv"}
    arquivos = [a for a in arquivos if not (a.suffix == ".zip" and a.stem in stems_csv)]
    if not arquivos:
        print(f"Nenhum arquivo em {PASTA}. Rode antes: python scripts/01_download_anp_precos.py")
        return

    resultados = []
    for a in arquivos:
        try:
            resultados.append(validar(a))
        except Exception as e:  # um arquivo ruim não deve impedir a checagem dos outros
            resultados.append({"arquivo": a.name, "ok": False, "faltando": f"ERRO: {e}"})

    tabela = pd.DataFrame(resultados)
    pd.set_option("display.width", 200)
    print(tabela.to_string(index=False))
    print(f"\n{tabela['ok'].sum()} de {len(tabela)} arquivos aprovados.")

    # Mostra as colunas do arquivo mais recente, para conferirmos o layout juntos.
    ultimo = arquivos[-1]
    conteudo = ler_bytes(ultimo)
    print(f"\nColunas de {ultimo.name}:")
    print(list(pd.read_csv(io.BytesIO(conteudo), sep=";", encoding=detectar_codificacao(conteudo), nrows=0).columns))


if __name__ == "__main__":
    main()
