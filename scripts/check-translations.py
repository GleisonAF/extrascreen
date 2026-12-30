#!/usr/bin/env python3
"""Confere os arquivos de tradução em src/extrascreen/locale/.

Acusa textos sem tradução, traduções que não são mais usadas e campos ({nome}, %s)
que não batem com o texto em português. Com ``--list`` só mostra os textos-fonte.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "extrascreen"
# mensagens só técnicas, iguais em qualquer idioma
SKIP = {"pipeline: %s", "gstreamer: %s%s (%s)"}
PERCENT = re.compile(r"%[#0-9.]*[a-z]")
BRACES = re.compile(r"\{(\w+)[^}]*\}")


def _texts(node: ast.AST) -> list[str]:
    """Textos de um argumento: constante ou ``a if x else b``."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.IfExp):
        return _texts(node.body) + _texts(node.orelse)
    return []


def source_texts() -> list[str]:
    found: dict[str, None] = {}
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            f = node.func
            marked = isinstance(f, ast.Name) and f.id in ("tr", "N_")
            logged = (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "log"
                      and f.attr in ("info", "warning", "error", "exception"))
            if marked or logged:
                found.update(dict.fromkeys(t for t in _texts(node.args[0]) if t and t not in SKIP))
    return list(found)


def problems(source: list[str], lang: str) -> list[str]:
    data = json.loads((SRC / "locale" / f"{lang}.json").read_text(encoding="utf-8"))
    out = [f"{lang}: falta traduzir: {t!r}" for t in source if not data.get(t)]
    out += [f"{lang}: não é mais usado: {t!r}" for t in data if t not in source]
    for t in source:
        new = data.get(t) or t
        # %s é preenchido pela posição, então a ordem importa; {nome} pode mudar de lugar
        if PERCENT.findall(t) != PERCENT.findall(new) or \
                sorted(BRACES.findall(t)) != sorted(BRACES.findall(new)):
            out.append(f"{lang}: campos diferentes: {t!r} -> {new!r}")
        if sorted(re.findall(r"</?\w+>", t)) != sorted(re.findall(r"</?\w+>", new)):
            out.append(f"{lang}: marcação diferente: {t!r}")
    return out


def main() -> int:
    source = source_texts()
    if "--list" in sys.argv:
        print(json.dumps(source, ensure_ascii=False, indent=1))
        return 0
    langs = sorted(p.stem for p in (SRC / "locale").glob("*.json"))
    bad = [p for lang in langs for p in problems(source, lang)]
    print("\n".join(bad) if bad else f"{len(source)} textos completos em: {', '.join(langs)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
