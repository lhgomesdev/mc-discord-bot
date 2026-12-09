import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from mcbot.bot import McBot, code_block, describe_players
from mcbot.config import Config
from mcbot.server import Players, Server

CONFIG = Config(token="t", channel_id=10, allowed_users=frozenset({1}), mc_dir=Path("."), service="mc", start_timeout=300)


def interaction(channel_id=10, user_id=1):
    return SimpleNamespace(
        channel_id=channel_id,
        user=SimpleNamespace(id=user_id),
        response=SimpleNamespace(send_message=AsyncMock()),
    )


def guard(i, exclusive=True, locked=False):
    async def go():
        bot = McBot(CONFIG, Server(AsyncMock()))
        if locked:
            await bot.lock.acquire()
        return await bot._guard(i, exclusive=exclusive)

    return asyncio.run(go())


def test_guard_allows_configured_user_and_channel():
    i = interaction()
    assert guard(i)
    i.response.send_message.assert_not_called()


def test_guard_rejects_other_channel_and_user_privately():
    for i in (interaction(channel_id=99), interaction(user_id=2)):
        assert not guard(i)
        assert i.response.send_message.call_args.kwargs["ephemeral"] is True


def test_guard_blocks_while_another_command_runs_except_status():
    assert not guard(interaction(), locked=True)
    assert guard(interaction(), exclusive=False, locked=True)


def test_commands_registered():
    async def go():
        return {c.name for c in McBot(CONFIG, Server(AsyncMock())).tree.get_commands()}

    assert asyncio.run(go()) == {"ligar", "desligar", "status"}


def test_code_block_keeps_tail_and_escapes_fences():
    out = code_block("x" * 2000 + "```fim", limit=100)
    assert out.startswith("```\n") and out.endswith("\n```")
    assert out.count("```") == 2
    assert "fim" in out


def test_describe_players():
    assert "ninguém online" in describe_players(Players(0, 20, []))
    assert describe_players(Players(2, 20, ["a", "b"])).endswith("2/20 online: a, b")
