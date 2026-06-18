"""
Mestre Paranormal — Bot de Discord para RPG de Ordem Paranormal
Ponto de entrada principal do bot
"""
import discord
from discord.ext import commands
import asyncio
import logging
import sys
import database
from config import DISCORD_TOKEN

# ─── CONFIGURAÇÃO DE LOGGING ──────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("MestreParanormal")

# ─── CONFIGURAÇÃO DO BOT ──────────────────────────────────────────────────────

# Intents padrão sem privilegiadas — bot funciona via slash commands (/jogar)
# Para ativar leitura de mensagens livres no canal, vá em:
# discord.com/developers/applications → Bot → Privileged Gateway Intents → Message Content Intent
intents = discord.Intents.default()


class MestreBot(commands.Bot):
    def __init__(self):
        super().__init__(
            command_prefix="!",
            intents=intents,
            help_command=None
        )

    async def setup_hook(self):
        """Executado durante a inicialização — carrega cogs e inicializa o banco"""
        logger.info("Inicializando banco de dados...")
        await database.inicializar_banco()
        logger.info("Banco de dados pronto!")

        cogs = ["cogs.ficha", "cogs.aventura", "cogs.util", "cogs.dados",
                "cogs.combate", "cogs.inventario", "cogs.sanidade", "cogs.progressao"]
        for cog in cogs:
            try:
                await self.load_extension(cog)
                logger.info(f"Cog carregado: {cog}")
            except Exception as e:
                logger.error(f"Erro ao carregar {cog}: {e}", exc_info=True)

            try:
                guild = discord.Object(id=1065790173293584504)
                self.tree.copy_global_to(guild=guild)
                synced = await self.tree.sync(guild=guild)
                logger.info(
                    f"Slash commands sincronizados: {len(synced)} comandos")
            except Exception as e:
                logger.error(f"Erro ao sincronizar comandos: {e}")

    async def on_ready(self):
        """Executado quando o bot estiver conectado e pronto"""
        logger.info(
            f"✅ Mestre Paranormal online como {self.user} (ID: {self.user.id})")
        logger.info(f"📡 Conectado a {len(self.guilds)} servidor(es)")
        await self.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="o Véu se rasgar | /ajuda"
            ),
            status=discord.Status.dnd
        )

    async def on_app_command_error(self, interaction: discord.Interaction, error):
        """Trata erros de slash commands"""
        logger.error(f"Erro em slash command: {error}", exc_info=True)
        msg = "❌ Ocorreu um erro inesperado. Tente novamente em instantes."
        try:
            if interaction.response.is_done():
                await interaction.followup.send(msg, ephemeral=True)
            else:
                await interaction.response.send_message(msg, ephemeral=True)
        except Exception:
            pass


# ─── ENTRY POINT ─────────────────────────────────────────────────────────────

async def main():
    bot = MestreBot()
    async with bot:
        await bot.start(DISCORD_TOKEN)


if __name__ == "__main__":
    asyncio.run(main())
