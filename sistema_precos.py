"""Ponto de entrada simples do projeto."""

from pathlib import Path
import runpy


runpy.run_path(
    str(Path(__file__).resolve().parent / "outputs" / "sistema_precos.py"),
    run_name="__main__",
)
