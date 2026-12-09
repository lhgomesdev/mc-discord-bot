import asyncio
import os

import discord
from discord import app_commands

TOKEN = os.environ["DISCORD_BOT_TOKEN"]
MC_DIR = os.path.expanduser("~/minecraft")
START_TIMEOUT = 300  # segundos esperando o servidor subir

# Só funciona neste canal e para estes usuários
ALLOWED_CHANNEL_ID = int(os.environ["MC_CHANNEL_ID"])
ALLOWED_USER_IDS = {int(x) for x in os.environ["MC_ALLOWED_USERS"].split(",") if x.strip()}

lock = asyncio.Lock()  # evita dois comandos ao mesmo tempo
watcher = None  # tarefa que avisa quando o servidor termina de subir


class Bot(discord.Client):
    def __init__(self):
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        # Registra os comandos só no servidor do canal; roda uma vez, não a cada reconexão
        channel = await self.fetch_channel(ALLOWED_CHANNEL_ID)
        guild = discord.Object(id=channel.guild.id)
        self.tree.copy_global_to(guild=guild)
        await self.tree.sync(guild=guild)
        self.tree.clear_commands(guild=None)
        await self.tree.sync()

    async def on_ready(self):
        print(f"Bot online como {self.user}", flush=True)


client = Bot()
tree = client.tree


async def run(*args, timeout=150):
    """Roda um comando dentro de ~/minecraft e devolve (código, saída)."""
    proc = await asyncio.create_subprocess_exec(
        *args,
        cwd=MC_DIR,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return 1, "tempo esgotado"
    return proc.returncode, out.decode(errors="replace").strip()


async def is_running() -> bool:
    code, out = await run("docker", "compose", "ps", "--status", "running", "--services")
    return code == 0 and "mc" in out.split()


async def rcon_list():
    """Saída do `list` via RCON, ou None se o RCON ainda não responde."""
    code, out = await run("docker", "compose", "exec", "-T", "mc", "rcon-cli", "list", timeout=20)
    return out if code == 0 else None


async def allowed(interaction: discord.Interaction) -> bool:
    if interaction.channel_id != ALLOWED_CHANNEL_ID:
        msg = "Use este comando no canal do servidor."
    elif interaction.user.id not in ALLOWED_USER_IDS:
        msg = "Você não tem permissão para usar este bot."
    elif lock.locked():
        msg = "Outro comando está em andamento, aguarde."
    else:
        return True
    await interaction.response.send_message(msg, ephemeral=True)
    return False


async def announce_when_online():
    """Depois do /ligar, consulta o servidor a cada 5 s e avisa no canal quando ele estiver no ar."""
    channel = client.get_channel(ALLOWED_CHANNEL_ID) or await client.fetch_channel(ALLOWED_CHANNEL_ID)
    for _ in range(START_TIMEOUT // 5):
        await asyncio.sleep(5)
        if not await is_running():
            await channel.send("⚠️ O servidor parou durante a inicialização. Veja `docker compose logs mc`.")
            return
        if await rcon_list() is not None:
            await channel.send("✅ Servidor no ar, pode entrar!")
            return
    await channel.send("⚠️ O servidor ainda não respondeu depois de 5 min. Use /status para acompanhar.")


def stop_watcher():
    global watcher
    if watcher and not watcher.done():
        watcher.cancel()
    watcher = None


@tree.command(name="ligar", description="Liga o servidor de Minecraft")
async def ligar(interaction: discord.Interaction):
    global watcher
    if not await allowed(interaction):
        return
    await interaction.response.defer(thinking=True)
    async with lock:
        if await is_running():
            await interaction.followup.send("O servidor já está ligado.")
            return
        code, out = await run("docker", "compose", "up", "-d")
    if code != 0:
        await interaction.followup.send(f"Erro ao ligar:\n```{out[-1500:]}```")
        return
    await interaction.followup.send("Ligando o servidor. Aviso aqui quando ele estiver no ar.")
    stop_watcher()
    watcher = asyncio.create_task(announce_when_online())


@tree.command(name="desligar", description="Desliga o servidor de Minecraft (salva o mundo)")
async def desligar(interaction: discord.Interaction):
    if not await allowed(interaction):
        return
    await interaction.response.defer(thinking=True)
    stop_watcher()
    async with lock:
        if not await is_running():
            await interaction.followup.send("O servidor já está desligado.")
            return
        code, out = await run("docker", "compose", "stop", "-t", "90", "mc")
    if code == 0:
        await interaction.followup.send(f"Servidor desligado por {interaction.user.mention}. Mundo salvo.")
    else:
        await interaction.followup.send(f"Erro ao desligar:\n```{out[-1500:]}```")


@tree.command(name="status", description="Mostra se o servidor está ligado e quem está online")
async def status(interaction: discord.Interaction):
    if not await allowed(interaction):
        return
    await interaction.response.defer(thinking=True)
    if not await is_running():
        await interaction.followup.send("Servidor desligado.")
        return
    out = await rcon_list()
    if out is None:
        await interaction.followup.send("Servidor ligado, mas ainda iniciando (RCON não respondeu).")
    else:
        await interaction.followup.send(f"Servidor ligado.\n```{out}```")


@tree.error
async def on_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    print(f"Erro no comando: {error!r}", flush=True)
    try:
        if interaction.response.is_done():
            await interaction.followup.send("Deu erro inesperado. Veja os logs do bot.")
        else:
            await interaction.response.send_message("Deu erro inesperado. Veja os logs do bot.", ephemeral=True)
    except discord.HTTPException:
        pass


client.run(TOKEN)
