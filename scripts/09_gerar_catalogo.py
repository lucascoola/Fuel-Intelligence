"""
Passo 1.7 — Gera docs/data_catalog.md: o inventário de todos os dados da Etapa 1.

Para cada arquivo em data/raw e data/reference: fonte, tamanho, registros e data
do último download (tirada do manifesto). Rode de novo sempre que baixar algo:
o inventário nunca é escrito à mão, então nunca fica desatualizado.
"""

import io
import json
import zipfile
from datetime import datetime
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
PASTAS = [RAIZ / "data" / "raw", RAIZ / "data" / "reference"]
MANIFESTO = RAIZ / "data" / "raw" / "manifesto_downloads.csv"
SAIDA = RAIZ / "docs" / "data_catalog.md"

# Arquivos que não são dados: controle do projeto e arquivos de sistema do Windows/macOS
# (desktop.ini e Thumbs.db aparecem sozinhos em pastas sincronizadas, como OneDrive).
IGNORAR = {".gitkeep", "manifesto_downloads.csv", "desktop.ini", "Thumbs.db", ".DS_Store"}


def contar_registros(arq: Path) -> str:
    """Linhas de dados (CSV), elementos (JSON) ou polígonos (GeoJSON)."""
    try:
        if arq.suffix == ".zip":
            with zipfile.ZipFile(arq) as z:
                return str(sum(z.read(n).count(b"\n") - 1 for n in z.namelist() if n.lower().endswith(".csv")))
        if arq.suffix == ".csv":
            with open(arq, "rb") as f:
                return str(sum(1 for _ in f) - 1)
        if arq.suffix in (".json", ".geojson"):
            dados = json.loads(arq.read_text(encoding="utf-8"))
            if isinstance(dados, dict):
                for chave in ("features", "elements"):
                    if chave in dados:
                        return str(len(dados[chave]))
            if isinstance(dados, list) and dados and isinstance(dados[0], dict) and "resultados" in dados[0]:
                return str(len(dados[0]["resultados"][0]["series"]))  # formato SIDRA
            return str(len(dados))
    except Exception as e:
        return f"erro: {e}"
    return "-"


def main() -> None:
    ultimo = {}
    if MANIFESTO.exists():
        m = pd.read_csv(MANIFESTO, dtype=str)
        m = m[m["status"] == "baixado"].sort_values("registrado_em")
        ultimo = m.groupby("arquivo")[["fonte", "registrado_em"]].last().to_dict("index")

    linhas = []
    for pasta in PASTAS:
        for arq in sorted(pasta.rglob("*")):
            if not arq.is_file() or arq.name in IGNORAR or arq.suffix in (".part", ".md"):
                continue
            rel = arq.relative_to(RAIZ).as_posix()
            info = ultimo.get(rel, {})
            linhas.append({
                "arquivo": rel,
                "fonte": info.get("fonte", "referência manual" if "reference" in rel else "baixado à mão"),
                "MB": f"{arq.stat().st_size / 1e6:.1f}",
                "registros": contar_registros(arq),
                "baixado_em": info.get("registrado_em", datetime.fromtimestamp(arq.stat().st_mtime).isoformat(timespec="seconds")),
            })

    df = pd.DataFrame(linhas)
    cabecalho = (
        "# Inventário de dados\n\n"
        f"Gerado automaticamente por `scripts/09_gerar_catalogo.py` em {datetime.now():%d/%m/%Y %H:%M}. "
        "Não edite à mão.\n\n"
        f"{len(df)} arquivos, {df['MB'].astype(float).sum():,.0f} MB no total.\n\n"
        "Arquivos com fonte \"baixado à mão\" não passaram pelos scripts: baixe-os de novo pelo script "
        "para manter o projeto reproduzível.\n\n"
    )
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(cabecalho + df.to_markdown(index=False) + "\n", encoding="utf-8")
    print(f"Inventário gerado: {SAIDA.relative_to(RAIZ)} ({len(df)} arquivos)")
    print(df.groupby("fonte").size().to_string())


if __name__ == "__main__":
    main()
