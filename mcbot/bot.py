"""Comandos de Discord: /ligar, /desligar e /status."""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

import discord
from discord import app_commands

from .config import Config
from .server import Players, Server

log = logging.getLogger("mcbot")


def code_block(text: str, limit: int = 1500) -> str:
    """Últimos `limit` caracteres da saída, sem quebrar o bloco de código."""
    text = (text or "(sem saída)")[-limit:].replace("```", "`​``")
    return f"```\n{text}\n```"


def describe_players(p: Players) -> str:
    if not p.names:
        return f"Servidor ligado, ninguém online (0/{p.max})."
    return f"Servidor ligado, {p.online}/{p.max} online: " + ", ".join(p.names)


class McBot(discord.Client):
    def __init__(self, config: Config, server: Server):
        super().__init__(intents=discord.Intents.default())
        self.config = config
        self.server = server
        self.tree = app_commands.CommandTree(self)
        self.tree.on_error = self.on_app_command_error
        self.lock = asyncio.Lock()
        self._watch: Optional[asyncio.Task] = None
        self._register_commands()

    async def setup_hook(self) -> None:
        # Comandos só na guilda do canal configurado; roda uma vez, não a cada reconexão
        channel = await self.fetch_channel(self.config.channel_id)
        guild_id = getattr(getattr(channel, "guild", None), "id", None)
        if guild_id is None:
            raise RuntimeError("MC_CHANNEL_ID precisa ser um canal de servidor, não uma DM")
        guild = discord.Object(id=guild_id)
        self.tree.copy_global_to(guild=guild)
        await self.tree.sync(guild=guild)
        self.tree.clear_commands(guild=None)
        await self.tree.sync()

    async def on_ready(self) -> None:
        log.info("Bot online como %s", self.user)

    # ---------- utilidades ----------

    async def _guard(self, interaction: discord.Interaction, exclusive: bool = True) -> bool:
        """Só o canal configurado e os usuários autorizados; comandos que mexem no servidor rodam um por vez."""
        if interaction.channel_id != self.config.channel_id:
            await interaction.response.send_message("Use este comando no canal do servidor.", ephemeral=True)
            return False
        if interaction.user.id not in self.config.allowed_users:
            await interaction.response.send_message("Você não tem permissão para usar este bot.", ephemeral=True)
            return False
        if exclusive and self.lock.locked():
            await interaction.response.send_message("Outro comando está em andamento, aguarde.", ephemeral=True)
            return False
        return True

    async def _channel(self) -> discord.abc.Messageable:
        channel = self.get_channel(self.config.channel_id)
        return channel or await self.fetch_channel(self.config.channel_id)

    def _stop_watch(self) -> None:
        if self._watch and not self._watch.done():
            self._watch.cancel()
        self._watch = None

    async def _announce_when_online(self) -> None:
        result = await self.server.wait_until_online(self.config.start_timeout)
        minutos = max(1, round(self.config.start_timeout / 60))
        messages = {
            "online": "✅ Servidor no ar, pode entrar!",
            "stopped": "⚠️ O servidor parou durante a inicialização. Veja os logs com `docker compose logs " + self.server.service + "`.",
            "timeout": f"⚠️ Já se passaram {minutos} min e o servidor ainda não respondeu. Use /status para acompanhar.",
        }
        await (await self._channel()).send(messages[result])

    def _watch_startup(self) -> None:
        self._stop_watch()
        self._watch = asyncio.create_task(self._announce_when_online())
        self._watch.add_done_callback(_log_task_error)

    # ---------- comandos ----------

    def _register_commands(self) -> None:
        @self.tree.command(name="ligar", description="Liga o servidor de Minecraft")
        async def ligar(interaction: discord.Interaction):
            if not await self._guard(interaction):
                return
            await interaction.response.defer(thinking=True)
            async with self.lock:
                if await self.server.is_running():
                    await interaction.followup.send("O servidor já está ligado.")
                    return
                code, out = await self.server.start()
                if code != 0:
                    await interaction.followup.send("Erro ao ligar:\n" + code_block(out))
                    return
            await interaction.followup.send(
                f"Ligando o servidor a pedido de {interaction.user.mention}. Aviso aqui quando estiver no ar."
            )
            self._watch_startup()

        @self.tree.command(name="desligar", description="Desliga o servidor de Minecraft (salva o mundo)")
        async def desligar(interaction: discord.Interaction):
            if not await self._guard(interaction):
                return
            await interaction.response.defer(thinking=True)
            self._stop_watch()
            async with self.lock:
                if not await self.server.is_running():
                    await interaction.followup.send("O servidor já está desligado.")
                    return
                await self.server.rcon("say", "Servidor desligando, até a próxima!", timeout=10)
                code, out = await self.server.stop()
                if code != 0:
                    await interaction.followup.send("Erro ao desligar:\n" + code_block(out))
                    return
            await interaction.followup.send(f"Servidor desligado por {interaction.user.mention}. Mundo salvo.")

        @self.tree.command(name="status", description="Mostra se o servidor está ligado e quem está online")
        async def status(interaction: discord.Interaction):
            if not await self._guard(interaction, exclusive=False):
                return
            await interaction.response.defer(thinking=True)
            if not await self.server.is_running():
                await interaction.followup.send("Servidor desligado.")
                return
            players = await self.server.players()
            if players is None:
                await interaction.followup.send("Servidor ligado, mas ainda iniciando (RCON não respondeu).")
            else:
                await interaction.followup.send(describe_players(players))

    async def on_app_command_error(
        self, interaction: discord.Interaction, error: app_commands.AppCommandError
    ) -> None:
        log.exception("Erro no comando %s", getattr(interaction.command, "name", "?"), exc_info=error)
        msg = "Deu erro inesperado. Veja os logs do bot."
        try:
            if interaction.response.is_done():
                await interaction.followup.send(msg, ephemeral=True)
            else:
                await interaction.response.send_message(msg, ephemeral=True)
        except discord.HTTPException:
            pass


def _log_task_error(task: asyncio.Task) -> None:
    if not task.cancelled() and task.exception():
        log.error("Falha ao acompanhar a inicialização", exc_info=task.exception())
