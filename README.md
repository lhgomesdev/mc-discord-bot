# mc-discord-bot

Bot de Discord (discord.py) que liga, desliga e mostra o status de um servidor de Minecraft rodando em Docker.

## Comandos

| Comando     | O que faz                                                   |
|-------------|-------------------------------------------------------------|
| `/ligar`    | Liga o servidor (`docker compose up -d`) e avisa no canal quando ele estiver no ar |
| `/desligar` | Desliga o servidor, salvando o mundo                                       |
| `/status`   | Mostra se o servidor está ligado e quem está online (RCON)                 |

**Importante:** o bot só responde no canal configurado em `MC_CHANNEL_ID` e apenas para os usuários listados em `MC_ALLOWED_USERS`. Qualquer outro canal ou usuário recebe uma recusa que só ele vê.

Depois do `/ligar`, o bot consulta o servidor a cada 5 s e avisa no canal quando ele estiver no ar (ou se cair durante a inicialização, ou se não responder em 5 min).

## Pré-requisitos

- Docker e Docker Compose
- Python 3
- Um servidor Minecraft rodando via `docker-compose.yml` em `~/minecraft`, com o serviço chamado `mc` e RCON habilitado
- Linux com systemd (para rodar como serviço de usuário)

## Criando o bot no Discord

1. Acesse o [Discord Developer Portal](https://discord.com/developers/applications) e crie uma aplicação.
2. Na aba **Bot**, crie o bot e copie o token (guarde-o em segredo).
3. Na aba **OAuth2 → URL Generator**, marque os escopos `bot` e `applications.commands`, e use a URL gerada para convidar o bot ao seu servidor.

## Instalação

```bash
cd ~/minecraft/bot
python -m venv venv
./venv/bin/pip install -r requirements.txt
```

## Configuração

Crie o arquivo `~/minecraft/.env` (fora da pasta do bot, nunca o versione) com base no `.env.example`:

```
DISCORD_BOT_TOKEN=token_do_bot
MC_CHANNEL_ID=id_do_canal
MC_ALLOWED_USERS=id1,id2,id3
```

- `DISCORD_BOT_TOKEN`: token do bot, obtido no Developer Portal.
- `MC_CHANNEL_ID`: ID do único canal onde os comandos funcionam.
- `MC_ALLOWED_USERS`: IDs dos usuários autorizados, separados por vírgula.

Para copiar IDs, ative o **Modo Desenvolvedor** em Discord → Configurações → Avançado, depois clique com o botão direito no canal ou usuário e escolha **Copiar ID**.

Proteja o arquivo: `chmod 600 ~/minecraft/.env`.

## Rodando como serviço (systemd)

```bash
systemctl --user link ~/minecraft/bot/mc-discord-bot.service
systemctl --user enable --now mc-discord-bot
journalctl --user -u mc-discord-bot -f
```

A unit lê as variáveis de `~/minecraft/.env` via `EnvironmentFile`.

## Atualizando

```bash
cd ~/minecraft/bot
git pull
./venv/bin/pip install -r requirements.txt
systemctl --user restart mc-discord-bot
```

## Licença

[MIT](LICENSE)
