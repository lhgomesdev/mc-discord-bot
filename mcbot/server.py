"""Controle do servidor de Minecraft via `docker compose`, sem nada de Discord."""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable, List, Optional, Tuple

# Executa um comando e devolve (código de saída, saída combinada)
Runner = Callable[..., Awaitable[Tuple[int, str]]]


def subprocess_runner(cwd: Path) -> Runner:
    async def run(*args: str, timeout: float = 150) -> Tuple[int, str]:
        try:
            proc = await asyncio.create_subprocess_exec(
                *args,
                cwd=str(cwd),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except FileNotFoundError:
            return 127, f"comando não encontrado: {args[0]}"
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return 124, f"tempo esgotado ({timeout:.0f}s)"
        return proc.returncode or 0, out.decode(errors="replace").strip()

    return run


@dataclass
class Players:
    online: int
    max: int
    names: List[str] = field(default_factory=list)


_COLOR = re.compile(r"§.")
# "There are 2 of a max of 20 players online: a, b" (vanilla/Paper) ou "There are 2/20 players online: a, b"
_LIST = re.compile(r"There are (\d+)(?: of a max of |/)(\d+) players online:?\s*(.*)", re.S)


def parse_players(text: str) -> Optional[Players]:
    m = _LIST.search(_COLOR.sub("", text))
    if not m:
        return None
    names = [n.strip() for n in m.group(3).split(",") if n.strip()]
    return Players(int(m.group(1)), int(m.group(2)), names)


class Server:
    def __init__(self, run: Runner, service: str = "mc"):
        self._run = run
        self.service = service

    async def is_running(self) -> bool:
        code, out = await self._run("docker", "compose", "ps", "--status", "running", "--services", timeout=30)
        return code == 0 and self.service in out.split()

    async def start(self) -> Tuple[int, str]:
        return await self._run("docker", "compose", "up", "-d")

    async def stop(self, grace: int = 90) -> Tuple[int, str]:
        return await self._run("docker", "compose", "stop", "-t", str(grace), self.service, timeout=grace + 60)

    async def rcon(self, *command: str, timeout: float = 20) -> Tuple[int, str]:
        return await self._run("docker", "compose", "exec", "-T", self.service, "rcon-cli", *command, timeout=timeout)

    async def players(self) -> Optional[Players]:
        """Jogadores online, ou None se o RCON ainda não responde."""
        code, out = await self.rcon("list")
        return parse_players(out) if code == 0 else None

    async def wait_until_online(
        self,
        timeout: float,
        interval: float = 5,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> str:
        """Espera o RCON responder. Devolve "online", "stopped" (o contêiner caiu) ou "timeout"."""
        deadline = clock() + timeout
        while True:
            if not await self.is_running():
                return "stopped"
            if await self.players() is not None:
                return "online"
            if clock() >= deadline:
                return "timeout"
            await sleep(interval)
