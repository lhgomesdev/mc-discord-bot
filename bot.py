import asyncio
import os

import discord
from discord import app_commands

TOKEN = os.environ["DISCORD_BOT_TOKEN"]
MC_DIR = os.path.expanduser("~/minecraft")

# Só funciona neste canal e para estes usuários
ALLOWED_CHANNEL_ID = int(os.environ["MC_CHANNEL_ID"])
ALLOWED_USER_IDS = {int(x) for x in os.environ["MC_ALLOWED_USERS"].split(",") if x.strip()}

intents = discord.Intents.default()
client = discord.Client(intents=intents)
tree = app_commands.CommandTree(client)
lock = asyncio.Lock()  # evita dois comandos ao mesmo tempo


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


async def allowed(interaction: discord.Interaction) -> bool:
    if (
        interaction.channel_id == ALLOWED_CHANNEL_ID
        and interaction.user.id in ALLOWED_USER_IDS
    ):
        return True
    msg = (
        "Use este comando no canal do servidor."
        if interaction.channel_id != ALLOWED_CHANNEL_ID
        else "Você não tem permissão para usar este bot."
    )
    await interaction.response.send_message(msg, ephemeral=True)
    return False


async def is_running() -> bool:
    code, out = await run("docker", "compose", "ps", "--status", "running", "--services")
    return code == 0 and "mc" in out.split()


@tree.command(name="ligar", description="Liga o servidor de Minecraft")
@app_commands.check(allowed)
async def ligar(interaction: discord.Interaction):
    await interaction.response.defer(thinking=True)
    if lock.locked():
        await interaction.followup.send("Outro comando está em andamento, aguarde.")
        return
    async with lock:
        if await is_running():
            await interaction.followup.send("O servidor já está ligado.")
            return
        code, out = await run("docker", "compose", "up", "-d")
        if code == 0:
            await interaction.followup.send(
                "Ligando o servidor. Em 1 ou 2 minutos ele estará no ar; o aviso aparece aqui."
            )
        else:
            await interaction.followup.send(f"Erro ao ligar:\n```{out[-1500:]}```")


@tree.command(name="desligar", description="Desliga o servidor de Minecraft (salva o mundo)")
@app_commands.check(allowed)
async def desligar(interaction: discord.Interaction):
    await interaction.response.defer(thinking=True)
    if lock.locked():
        await interaction.followup.send("Outro comando está em andamento, aguarde.")
        return
    async with lock:
        if not await is_running():
            await interaction.followup.send("O servidor já está desligado.")
            return
        code, out = await run("docker", "compose", "stop", "-t", "90", "mc")
        if code == 0:
            await interaction.followup.send(
                f"Servidor desligado por {interaction.user.mention}. Mundo salvo."
            )
        else:
            await interaction.followup.send(f"Erro ao desligar:\n```{out[-1500:]}```")


@tree.command(name="status", description="Mostra se o servidor está ligado e quem está online")
@app_commands.check(allowed)
async def status(interaction: discord.Interaction):
    await interaction.response.defer(thinking=True)
    if not await is_running():
        await interaction.followup.send("Servidor desligado.")
        return
    code, out = await run("docker", "compose", "exec", "-T", "mc", "rcon-cli", "list", timeout=20)
    if code == 0:
        await interaction.followup.send(f"Servidor ligado.\n```{out}```")
    else:
        await interaction.followup.send("Servidor ligado, mas ainda iniciando (RCON não respondeu).")


@tree.error
async def on_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    # Falha de permissão já foi respondida dentro do check
    if isinstance(error, app_commands.CheckFailure):
        return
    print(f"Erro no comando: {error!r}", flush=True)
    try:
        if interaction.response.is_done():
            await interaction.followup.send("Deu erro inesperado. Veja os logs do bot.")
        else:
            await interaction.response.send_message(
                "Deu erro inesperado. Veja os logs do bot.", ephemeral=True
            )
    except discord.HTTPException:
        pass


@client.event
async def on_ready():
    channel = await client.fetch_channel(ALLOWED_CHANNEL_ID)
    guild = channel.guild

    tree.copy_global_to(guild=guild)
    await tree.sync(guild=guild)

    tree.clear_commands(guild=None)
    await tree.sync()

    print(f"Bot online como {client.user}", flush=True)


client.run(TOKEN)