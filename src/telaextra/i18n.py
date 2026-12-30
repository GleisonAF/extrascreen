"""Idiomas da interface.

O texto-fonte é o português: ele é a própria chave de tradução. Cada outro idioma
tem um arquivo ``locale/<código>.json`` com pares ``"texto em português": "tradução"``.
Texto sem tradução aparece em português.

Uso:
  * ``tr("texto")``              traduz na hora;
  * ``tr("oi, {nome}", nome=x)`` traduz e preenche os campos;
  * ``N_("texto")``              só marca (constantes traduzidas depois com ``tr``).

``scripts/check-translations.py`` confere se os arquivos estão completos.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from importlib import resources

SOURCE = "pt_BR"
FALLBACK = "en"          # idioma do sistema sem tradução
# nome de cada idioma escrito nele mesmo, para ser reconhecido em qualquer interface
LANGUAGES = {"pt_BR": "Português (Brasil)", "en": "English", "es": "Español", "zh_CN": "简体中文"}

_current = SOURCE
_catalog: dict[str, str] = {}


def N_(text: str) -> str:  # noqa: N802
    return text


@lru_cache(maxsize=None)
def catalog(lang: str) -> dict[str, str]:
    if lang == SOURCE:
        return {}
    path = resources.files(__package__).joinpath("locale", f"{lang}.json")
    return json.loads(path.read_text(encoding="utf-8"))


def match(locale_name: str) -> str | None:
    """Idioma disponível para um nome de locale (``es_MX.UTF-8`` -> ``es``)."""
    base = locale_name.split(".")[0].split("@")[0].replace("-", "_")
    if base in LANGUAGES:
        return base
    prefix = base.split("_")[0].lower()
    return next((code for code in LANGUAGES if code.split("_")[0] == prefix), None)


def system_language(env=None) -> str:
    env = os.environ if env is None else env
    names = [n for n in env.get("LANGUAGE", "").split(":") if n]
    names.append(env.get("LC_ALL") or env.get("LC_MESSAGES") or env.get("LANG") or "")
    return next((m for m in map(match, names) if m), FALLBACK)


def set_language(code: str = "auto") -> str:
    """Troca o idioma do processo; ``auto`` segue o sistema. Devolve o idioma em uso."""
    global _current, _catalog
    lang = code if code in LANGUAGES else system_language()
    try:
        _catalog = catalog(lang)
    except (OSError, ValueError):
        lang, _catalog = SOURCE, {}
    _current = lang
    return lang


def current_language() -> str:
    return _current


def tr(text: str, **fields) -> str:
    text = _catalog.get(text) or text
    return text.format(**fields) if fields else text


def variants(text: str) -> list[str]:
    """O texto em todos os idiomas (para reconhecer uma mensagem já traduzida)."""
    return [text] + [t for lang in LANGUAGES if (t := catalog(lang).get(text))]
