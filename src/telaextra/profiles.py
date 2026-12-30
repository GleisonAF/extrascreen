"""Perfis de imagem prontos (tabela de comparação na aba Opções).

As notas de fluidez e de imagem (1 a 5) vêm das medições com o app oficial no
iPhone pelo cabo USB (ver docs/RELATORIO-DESEMPENHO.md):
  * resolução nativa/720p: ~28-29 quadros/s, ~43 ms do envio à confirmação;
  * 1080p acima da tela do aparelho: ~17 quadros/s, ~70 ms;
  * qualidade 75 (QP 23): ~0,6-2,4 Mbit/s conforme o conteúdo.
O app do aparelho também limita os quadros/s (o iPhone testado pede 30).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Profile:
    id: str
    name: str
    resolution: str      # auto | 720p | 1080p | 1440p | 2160p
    fps: int
    quality: int         # 1..100
    image: int           # nota 1..5
    fluidity: int        # nota 1..5
    network: str         # baixo | médio | alto
    hint: str


PROFILES: list[Profile] = [
    Profile("fluidez", "Máxima fluidez", "720p", 60, 60, 2, 5, "baixo",
            "Resposta mais rápida; texto um pouco menos nítido"),
    Profile("equilibrado", "Equilibrado (recomendado)", "auto", 60, 75, 4, 4, "médio",
            "Resolução do aparelho; bom para o dia a dia"),
    Profile("qualidade", "Máxima qualidade", "auto", 30, 95, 5, 3, "alto",
            "Texto e imagens mais nítidos; mais rede e um pouco mais de atraso"),
    Profile("area", "Mais área de trabalho", "1080p", 30, 80, 4, 2, "alto",
            "Full HD: cabem mais janelas, letras menores; menos fluido em celulares"),
    Profile("economia", "Economia de rede e bateria", "720p", 30, 50, 2, 3, "baixo",
            "Para Wi-Fi fraco ou 2,4 GHz"),
]

BY_ID = {p.id: p for p in PROFILES}
CUSTOM = "personalizado"
DEFAULT = "equilibrado"


def settings_for(profile_id: str) -> dict:
    p = BY_ID[profile_id]
    return {"profile": p.id, "resolution": p.resolution, "fps": p.fps, "quality": p.quality}


def matching_profile(cfg: dict) -> str:
    """Perfil cujos valores batem com a configuração atual (senão, personalizado)."""
    for p in PROFILES:
        if (cfg.get("resolution"), cfg.get("fps"), cfg.get("quality")) == (p.resolution, p.fps, p.quality):
            return p.id
    return CUSTOM
