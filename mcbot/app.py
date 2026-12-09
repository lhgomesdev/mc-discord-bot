"""Ponto de entrada: valida a configuração e sobe o bot."""

from __future__ import annotations

import sys

import discord

from .bot import McBot
from .config import ConfigError, load
from .server import Server, subprocess_runner


def main() -> None:
    try:
        config = load()
    except ConfigError as e:
        print(e, file=sys.stderr)
        sys.exit(2)

    discord.utils.setup_logging()
    server = Server(subprocess_runner(config.mc_dir), config.service)
    McBot(config, server).run(config.token, log_handler=None)
