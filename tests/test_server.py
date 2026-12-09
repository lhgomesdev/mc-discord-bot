import asyncio

from mcbot.server import Players, Server, parse_players


class FakeRunner:
    """Responde aos comandos do docker compose a partir de uma fila de respostas por subcomando."""

    def __init__(self, **answers):
        self.answers = {k: list(v) for k, v in answers.items()}
        self.calls = []

    async def __call__(self, *args, timeout=150):
        self.calls.append(args)
        key = args[2]  # ps | up | stop | exec
        queue = self.answers[key]
        return queue.pop(0) if len(queue) > 1 else queue[0]


RUNNING = (0, "mc\n")
STOPPED = (0, "")
LIST_OK = (0, "There are 1 of a max of 20 players online: Luiz")
RCON_DOWN = (1, "Failed to connect to RCON")


def run(coro):
    return asyncio.run(coro)


def test_parse_players_vanilla_and_paper_formats():
    assert parse_players("There are 0 of a max of 20 players online:") == Players(0, 20, [])
    assert parse_players("There are 2/10 players online: a, b") == Players(2, 10, ["a", "b"])
    assert parse_players("§6There are §c1§6 of a max of §c20§6 players online: §fBia") == Players(1, 20, ["Bia"])
    assert parse_players("Unknown command") is None


def test_is_running_matches_service_name():
    assert run(Server(FakeRunner(ps=[RUNNING])).is_running())
    assert not run(Server(FakeRunner(ps=[(0, "mc-backup\n")])).is_running())
    assert not run(Server(FakeRunner(ps=[(1, "docker down")])).is_running())


def test_players_none_while_rcon_is_down():
    assert run(Server(FakeRunner(exec=[RCON_DOWN])).players()) is None
    assert run(Server(FakeRunner(exec=[LIST_OK])).players()).names == ["Luiz"]


def test_stop_passes_grace_period():
    runner = FakeRunner(stop=[(0, "")])
    run(Server(runner).stop(grace=45))
    assert runner.calls[0] == ("docker", "compose", "stop", "-t", "45", "mc")


def wait(runner, timeout=30):
    now = [0.0]

    async def sleep(s):
        now[0] += s

    return run(Server(runner).wait_until_online(timeout, interval=5, sleep=sleep, clock=lambda: now[0]))


def test_wait_until_online_after_some_polls():
    runner = FakeRunner(ps=[RUNNING], exec=[RCON_DOWN, RCON_DOWN, LIST_OK])
    assert wait(runner) == "online"


def test_wait_detects_crash():
    assert wait(FakeRunner(ps=[RUNNING, STOPPED], exec=[RCON_DOWN])) == "stopped"


def test_wait_times_out():
    assert wait(FakeRunner(ps=[RUNNING], exec=[RCON_DOWN]), timeout=20) == "timeout"
