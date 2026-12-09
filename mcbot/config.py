"""Leitura e validação das variáveis de ambiente."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import FrozenSet, Mapping, Optional


class ConfigError(Exception):
    """Configuração ausente ou inválida; a mensagem lista todos os problemas."""


@dataclass(frozen=True)
class Config:
    token: str
    channel_id: int
    allowed_users: FrozenSet[int]
    mc_dir: Path
    service: str
    start_timeout: int


def load(env: Optional[Mapping[str, str]] = None) -> Config:
    env = os.environ if env is None else env
    erros = []

    token = env.get("DISCORD_BOT_TOKEN", "").strip()
    if not token:
        erros.append("DISCORD_BOT_TOKEN não definido")

    channel_id = _id(env.get("MC_CHANNEL_ID", ""), "MC_CHANNEL_ID", erros)

    allowed = set()
    for parte in env.get("MC_ALLOWED_USERS", "").split(","):
        if parte.strip():
            uid = _id(parte, "MC_ALLOWED_USERS", erros)
            if uid:
                allowed.add(uid)
    if not allowed and not any("MC_ALLOWED_USERS" in e for e in erros):
        erros.append("MC_ALLOWED_USERS vazio: liste os IDs autorizados, separados por vírgula")

    mc_dir = Path(env.get("MC_DIR", "~/minecraft")).expanduser()
    if not mc_dir.is_dir():
        erros.append(f"MC_DIR não existe: {mc_dir}")

    service = env.get("MC_SERVICE", "mc").strip() or "mc"

    start_timeout = 300
    raw_timeout = env.get("MC_START_TIMEOUT", "").strip()
    if raw_timeout:
        if raw_timeout.isdigit() and int(raw_timeout) > 0:
            start_timeout = int(raw_timeout)
        else:
            erros.append(f"MC_START_TIMEOUT deve ser um número de segundos: {raw_timeout!r}")

    if erros:
        raise ConfigError("Configuração inválida:\n- " + "\n- ".join(erros))

    return Config(
        token=token,
        channel_id=channel_id,
        allowed_users=frozenset(allowed),
        mc_dir=mc_dir,
        service=service,
        start_timeout=start_timeout,
    )


def _id(raw: str, nome: str, erros: list) -> int:
    raw = raw.strip()
    if raw.isdigit():
        return int(raw)
    erros.append(f"{nome} deve conter IDs numéricos do Discord: {raw!r}" if raw else f"{nome} não definido")
    return 0
