"""Configuração persistente em ~/.config/extrascreen/config.json."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from .i18n import LANGUAGES


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return Path(base) / "extrascreen"


@dataclass
class Config:
    mode: str = "auto"                 # auto | extend | mirror
    monitor: str = ""                  # monitor espelhado (vazio = principal)
    position: str = "right"            # right | left | above | below (tela estendida)
    fps: int = 60
    quality: int = 75
    bitrate_kbps: int = 8000
    encoder: str = "auto"              # auto | vaapi | x264
    codec: str = "auto"                # auto | h264 | mjpeg
    force_h264: bool = False           # H.264 mesmo quando o app pede JPEG (falha no app Android)
    mjpeg_devices: list = field(default_factory=list)  # aparelhos cujo H.264 falhou
    resolution: str = "auto"           # auto | 720p | 1080p | 1440p | 2160p
    scale: float = 1.0                 # 1.0, 0.75, 0.5 ... da resolução do aparelho
    port: int = 28252
    server_name: str = ""
    allow_public: bool = False
    usb_android: bool = True           # cabo USB com o app Android (modo acessório)
    approval: str = "ask"              # ask | auto | allowlist
    allowed_devices: dict = field(default_factory=dict)   # InstanceID -> nome
    input_enabled: bool = True
    touch_mode: str = "mouse"          # mouse (cursor visível) | touch (toque nativo, Wayland)
    reconnect_grace_s: int = 30
    start_on_login: bool = False
    language: str = "auto"             # auto (sistema) | pt_BR | en | es | zh_CN

    LIMITS = {"fps": (5, 120), "quality": (1, 100), "bitrate_kbps": (500, 100000),
              "port": (1024, 65535), "reconnect_grace_s": (0, 600)}
    CHOICES = {"mode": ("auto", "extend", "mirror"), "position": ("right", "left", "above", "below"),
               "encoder": ("auto", "vaapi", "x264"), "approval": ("ask", "auto", "allowlist"),
               "codec": ("auto", "h264", "mjpeg"), "touch_mode": ("mouse", "touch"),
               "resolution": ("auto", "720p", "1080p", "1440p", "2160p"),
               "language": ("auto", *LANGUAGES)}

    def validate(self) -> "Config":
        for k, (lo, hi) in self.LIMITS.items():
            setattr(self, k, max(lo, min(hi, int(getattr(self, k)))))
        for k, opts in self.CHOICES.items():
            if getattr(self, k) not in opts:
                setattr(self, k, opts[0])
        self.scale = max(0.25, min(1.0, float(self.scale)))
        if not isinstance(self.allowed_devices, dict):
            self.allowed_devices = {}
        return self

    def to_dict(self) -> dict:
        return asdict(self)

    def update(self, data: dict) -> "Config":
        names = {f.name for f in fields(self)}
        for k, v in data.items():
            if k in names:
                setattr(self, k, v)
        return self.validate()

    @classmethod
    def load(cls, path: Path | None = None) -> "Config":
        path = path or config_dir() / "config.json"
        cfg = cls()
        try:
            cfg.update(json.loads(path.read_text()))
        except FileNotFoundError:
            pass
        except (ValueError, OSError):
            # arquivo corrompido: guarda uma cópia e volta aos padrões
            try:
                path.rename(path.with_suffix(".json.invalido"))
            except OSError:
                pass
        return cfg.validate()

    def save(self, path: Path | None = None) -> None:
        path = path or config_dir() / "config.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False))
        tmp.replace(path)
