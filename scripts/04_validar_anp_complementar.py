"""
Passo 1.4 (validação) — Para cada CSV baixado no passo 1.4, mostra:
codificação, separador, número de linhas, colunas e as 3 primeiras linhas.
Não altera nada: só lê.

Uso:
    python scripts/04_validar_anp_complementar.py
"""

import csv
import io
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
PASTAS = [
    RAIZ / "data" / "raw" / "anp" / "precos" / "mensal",
    RAIZ / "data" / "raw" / "anp" / "postos",
    RAIZ / "data" / "raw" / "anp" / "vendas",
]


def inspecionar(arquivo: Path) -> None:
    conteudo = arquivo.read_bytes()
    try:
        texto = conteudo.decode("utf-8")
        cod = "utf-8"
    except UnicodeDecodeError:
        texto = conteudo.decode("latin-1")
        cod = "latin-1"
    # O Sniffer "adivinha" o separador olhando as primeiras linhas (; , ou tab).
    sep = csv.Sniffer().sniff(texto[:5000], delimiters=";,\t").delimiter
    df = pd.read_csv(io.StringIO(texto), sep=sep, dtype=str, nrows=3)
    linhas = texto.count("\n") - 1
    print(f"\n### {arquivo.relative_to(RAIZ).as_posix()}")
    print(f"{arquivo.stat().st_size / 1e6:.1f} MB | {cod} | separador '{sep}' | {linhas} linhas | {len(df.columns)} colunas")
    print(df.to_string(index=False, max_colwidth=25))


def main() -> None:
    arquivos = [a for p in PASTAS for a in sorted(p.rglob("*.csv"))]
    if not arquivos:
        print("Nenhum arquivo encontrado. Rode antes: python scripts/03_download_anp_complementar.py")
        return
    for a in arquivos:
        try:
            inspecionar(a)
        except Exception as e:
            print(f"\n### {a.name}: ERRO ao ler ({e})")
    print(f"\n{len(arquivos)} arquivo(s) inspecionado(s).")


if __name__ == "__main__":
    main()
