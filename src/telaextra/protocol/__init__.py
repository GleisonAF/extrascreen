"""Protocolo de rede compatível com os clientes spacedesk (SMPL 4.8).

Este pacote não faz I/O: só codifica e decodifica mensagens. A especificação,
escrita a partir da análise de interoperabilidade, está em docs/PROTOCOLO.md.
"""

from .constants import *  # noqa: F401,F403
from .messages import *  # noqa: F401,F403
from .discovery import *  # noqa: F401,F403
