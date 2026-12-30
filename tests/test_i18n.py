"""Idiomas: arquivos completos, escolha do idioma e mensagens reconhecidas em qualquer um."""

import importlib.util
import json
import logging
from pathlib import Path

import pytest

from extrascreen import i18n
from extrascreen.config import Config

ROOT = Path(__file__).resolve().parents[1]
OTHERS = [code for code in i18n.LANGUAGES if code != i18n.SOURCE]


@pytest.fixture(autouse=True)
def _restore():
    yield
    i18n.set_language(i18n.SOURCE)


def _checker():
    spec = importlib.util.spec_from_file_location("check_translations", ROOT / "scripts/check-translations.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("lang", OTHERS)
def test_translation_files_are_complete(lang):
    c = _checker()
    assert c.problems(c.source_texts(), lang) == []


@pytest.mark.parametrize("env,expected", [
    ({"LANG": "pt_BR.UTF-8"}, "pt_BR"), ({"LANG": "pt_PT.UTF-8"}, "pt_BR"),
    ({"LANG": "en_US.UTF-8"}, "en"), ({"LANG": "es_MX.UTF-8"}, "es"),
    ({"LANG": "zh_CN.UTF-8"}, "zh_CN"), ({"LANG": "zh_TW.UTF-8"}, "zh_CN"),
    ({"LANG": "fr_FR.UTF-8"}, "en"), ({"LANG": "C"}, "en"), ({}, "en"),
    ({"LANG": "en_US.UTF-8", "LC_ALL": "es_ES.UTF-8"}, "es"),
    ({"LANG": "fr_FR.UTF-8", "LANGUAGE": "fr:es:en"}, "es"),
])
def test_system_language(env, expected):
    assert i18n.system_language(env) == expected


def test_translate_and_fill():
    assert i18n.set_language("en") == "en"
    assert i18n.tr("Porta {porta}", porta=28252) == "Port 28252"
    assert i18n.tr("texto sem tradução") == "texto sem tradução"
    i18n.set_language("pt_BR")
    assert i18n.tr("Porta {porta}", porta=28252) == "Porta 28252"


def test_config_language():
    assert Config().language == "auto"
    assert Config().update({"language": "zh_CN"}).language == "zh_CN"
    assert Config().update({"language": "klingon"}).language == "auto"


@pytest.mark.parametrize("lang", list(i18n.LANGUAGES))
def test_error_hints_in_every_language(lang):
    """A orientação aparece no idioma atual, mesmo com o erro criado em outro."""
    from extrascreen.service import hint_for
    i18n.set_language(lang)
    no_connector = i18n.tr("nenhum conector de vídeo livre na GPU principal")
    msg = i18n.tr("nenhum backend de tela disponível ({motivos})", motivos=f"x11-extend: {no_connector}")
    expected = i18n.tr("Não há saída de vídeo livre para criar a tela estendida. Use o modo Espelhar "
                       "ou entre na sessão 'Ubuntu' (Wayland), que cria monitores virtuais sem hardware.")
    assert hint_for(msg) == expected
    assert hint_for("[Errno 98] Address already in use")
    assert hint_for(i18n.tr("helper falhou ({codigo}): {erro}", codigo=1, erro="x"))
    assert hint_for("outra coisa") == ""
    i18n.set_language("en")
    assert hint_for(msg).startswith("There is no free video output")


def test_log_for_interface_is_translated():
    from extrascreen.service import _BusLogHandler

    class Fake:
        lines: list = []

        def add_log(self, _level, msg):
            self.lines.append(msg)
    i18n.set_language("es")
    h = _BusLogHandler(Fake())
    h.emit(logging.LogRecord("extrascreen", logging.INFO, "", 0, "servidor iniciado na porta %d", (28252,), None))
    h.emit(logging.LogRecord("extrascreen", logging.INFO, "", 0, "100% sem argumentos", None, None))
    assert Fake.lines == ["servidor iniciado en el puerto 28252", "100% sem argumentos"]


def test_language_files_are_readable_utf8():
    for lang in OTHERS:
        raw = (ROOT / f"src/extrascreen/locale/{lang}.json").read_text(encoding="utf-8")
        assert "\\u" not in raw and json.loads(raw)
