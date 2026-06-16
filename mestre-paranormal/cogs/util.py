"""
Cog utilitário — comandos /status, /config e /ajuda
"""
import discord
from discord import app_commands
from discord.ext import commands
import database
from config import COR_EMBED, FOOTER_TEXT


def _embed_mestre(titulo: str, descricao: str) -> discord.Embed:
    embed = discord.Embed(title=titulo, description=descricao, color=COR_EMBED)
    embed.set_footer(text=FOOTER_TEXT)
    return embed


class UtilCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="status", description="Exibe seu PV, PE e Sanidade atuais rapidamente")
    async def status(self, interaction: discord.Interaction):
        """Mostra o status atual do personagem de forma rápida"""
        ficha = await database.obter_personagem(str(interaction.user.id))

        if not ficha:
            await interaction.response.send_message(
                embed=_embed_mestre(
                    "❌ Sem Ficha",
                    "Você não tem um personagem ainda. Use `/ficha` para criar um!"
                ),
                ephemeral=True
            )
            return

        # Calcula porcentagens para barras visuais
        def barra(atual, maximo, tamanho=10):
            cheio = int((atual / maximo) * tamanho) if maximo > 0 else 0
            return "█" * cheio + "░" * (tamanho - cheio)

        pv_pct = (ficha["pv_atual"] / ficha["pv_max"] * 100) if ficha["pv_max"] > 0 else 0
        pe_pct = (ficha["pe_atual"] / ficha["pe_max"] * 100) if ficha["pe_max"] > 0 else 0
        san_pct = (ficha["san_atual"] / ficha["san_max"] * 100) if ficha["san_max"] > 0 else 0

        # Cor baseada no status mais crítico
        cor = COR_EMBED
        if pv_pct <= 25 or san_pct <= 25:
            cor = 0xFF0000  # Vermelho crítico
        elif pv_pct <= 50 or san_pct <= 50:
            cor = 0xFF6600  # Laranja alerta

        embed = discord.Embed(
            title=f"📊 Status de {ficha['nome']}",
            color=cor
        )
        embed.set_thumbnail(url=interaction.user.display_avatar.url)

        embed.add_field(
            name="❤️ Pontos de Vida",
            value=f"`{barra(ficha['pv_atual'], ficha['pv_max'])}` {ficha['pv_atual']}/{ficha['pv_max']}",
            inline=False
        )
        embed.add_field(
            name="🔵 Pontos de Esforço",
            value=f"`{barra(ficha['pe_atual'], ficha['pe_max'])}` {ficha['pe_atual']}/{ficha['pe_max']}",
            inline=False
        )
        embed.add_field(
            name="🧠 Sanidade",
            value=f"`{barra(ficha['san_atual'], ficha['san_max'])}` {ficha['san_atual']}/{ficha['san_max']}",
            inline=False
        )

        # Condições de alerta
        alertas = []
        if ficha["pv_atual"] == 0:
            alertas.append("💀 **INCONSCIENTE** — PV zerado!")
        elif pv_pct <= 25:
            alertas.append("⚠️ Estado crítico — PV muito baixo")

        if ficha["san_atual"] <= 0:
            alertas.append("🌀 **ENLOUQUECENDO** — Sanidade perdida!")
        elif san_pct <= 25:
            alertas.append("😰 Sanidade crítica — risco de loucura")

        if alertas:
            embed.add_field(name="⚠️ Alertas", value="\n".join(alertas), inline=False)

        embed.set_footer(text=FOOTER_TEXT)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="config", description="[Admin] Configura o canal onde o bot pode narrar aventuras")
    @app_commands.describe(canal="Canal de texto onde as aventuras serão narradas")
    @app_commands.checks.has_permissions(administrator=True)
    async def config(self, interaction: discord.Interaction, canal: discord.TextChannel):
        """Configura o canal autorizado para aventuras no servidor"""
        if not interaction.guild:
            await interaction.response.send_message(
                "Este comando só pode ser usado em servidores.", ephemeral=True
            )
            return

        await database.salvar_configuracao_canal(str(interaction.guild.id), str(canal.id))

        await interaction.response.send_message(
            embed=_embed_mestre(
                "✅ Canal Configurado",
                f"As aventuras do Mestre Paranormal serão narradas em {canal.mention}.\n\n"
                "Os jogadores também podem usar o bot via DM."
            ),
            ephemeral=True
        )

    @config.error
    async def config_error(self, interaction: discord.Interaction, error):
        if isinstance(error, app_commands.MissingPermissions):
            await interaction.response.send_message(
                "❌ Apenas administradores podem configurar o canal.", ephemeral=True
            )

    @app_commands.command(name="ajuda", description="Exibe todos os comandos do Mestre Paranormal")
    async def ajuda(self, interaction: discord.Interaction):
        """Lista todos os comandos disponíveis"""
        embed = discord.Embed(
            title="📜 Mestre Paranormal — Guia de Comandos",
            description=(
                "Bot de RPG para o sistema **Ordem Paranormal**.\n"
                "Viva aventuras de terror investigativo narradas por IA!"
            ),
            color=COR_EMBED
        )

        embed.add_field(
            name="👤 Personagem",
            value=(
                "`/ficha` — Cria ou atualiza sua ficha de personagem\n"
                "`/verficha` — Exibe sua ficha completa\n"
                "`/status` — Mostra PV, PE e Sanidade rapidamente"
            ),
            inline=False
        )

        embed.add_field(
            name="⚔️ Aventura",
            value=(
                "`/aventura` — Abre o menu de aventuras\n"
                "↳ 🗺️ **Nova Aventura** — Inicia uma nova história\n"
                "↳ ▶️ **Continuar** — Retoma onde parou\n"
                "↳ 🔚 **Encerrar** — Finaliza com resumo épico\n\n"
                "`/jogar <ação>` — **Envie sua ação ao Mestre durante a aventura**\n"
                "Exemplo: `/jogar Examino o cadáver com cuidado`"
            ),
            inline=False
        )

        embed.add_field(
            name="👥 Aventura em Grupo (até 4 agentes)",
            value=(
                "`/convidar @jogador` — Convida outro jogador para sua aventura ativa\n"
                "↳ O convidado recebe um embed com **✅ Aceitar** e **❌ Recusar**\n"
                "↳ Cada jogador usa `/jogar` normalmente — o Mestre narra o grupo\n"
                "↳ O Mestre IA aplica STATUS separado para cada agente afetado\n\n"
                "`/sair_aventura` — Sai de uma aventura em grupo (apenas convidados)\n"
                "↳ Líderes encerram pelo menu `/aventura` → Encerrar"
            ),
            inline=False
        )

        embed.add_field(
            name="⚙️ Configuração (Admin)",
            value="`/config #canal` — Define o canal de aventuras no servidor",
            inline=False
        )

        embed.add_field(
            name="🎒 Inventário",
            value=(
                "`/inventario` — Exibe todos os seus itens\n"
                "`/item adicionar <nome>` — Guarda um item encontrado\n"
                "`/item remover <nome>` — Descarta um item\n"
                "`/usar <item>` — Usa o item e o Mestre narra o efeito\n"
                "↳ Itens de cura aplicam PV/PE/SAN automaticamente\n"
                "↳ Itens consumíveis são removidos do inventário após uso"
            ),
            inline=False
        )

        embed.add_field(
            name="📋 Sessão",
            value=(
                "`/resumo` — Gera um relatório de campo oficial do Ordo Realitas\n"
                "↳ Linha do tempo de eventos, ameaças identificadas e pistas coletadas\n"
                "↳ Avaliação psicológica do agente e recomendações táticas\n"
                "↳ Disponível enquanto houver uma aventura ativa"
            ),
            inline=False
        )

        embed.add_field(
            name="🔮 Progressão",
            value=(
                "`/subir_nex` — Avança o NEX (5% → 10% → … → 99%)\n"
                "↳ Cada nível concede PV, PE e SAN extras conforme sua classe\n"
                "↳ Marcos (NEX 10, 20, 30, 50, 75, 99%) desbloqueiam habilidades únicas\n"
                "`/habilidades` — Lista habilidades ativas e as próximas a desbloquear\n"
                "↳ Títulos: Recruta → Iniciado → Agente → Veterano → … → Lenda do Ordo"
            ),
            inline=False
        )

        embed.add_field(
            name="🧠 Sanidade",
            value=(
                "`/san ver` — Painel com barra, estado psicológico e limiares\n"
                "`/san dano <valor> [causa]` — Aplica dano de SAN\n"
                "↳ Ao cruzar um limiar, o Mestre narra um evento de choque automático\n"
                "↳ Estados: Estável → Abalado → Perturbado → Traumatizado → Em Colapso\n"
                "`/san recuperar <valor> [causa]` — Recupera SAN\n"
                "`/san crise [gatilho]` — Força narração de crise sem alterar SAN"
            ),
            inline=False
        )

        embed.add_field(
            name="⚔️ Combate",
            value=(
                "`/inimigo <nome> <pv>` — Registra um inimigo para rastrear PV\n"
                "`/atacar <alvo> [tipo]` — Ataca com acerto e dano automáticos\n"
                "↳ Tipos: **Corpo a Corpo** (Força) | **Distância** (Agilidade) | **Habilidade** (Presença, custa PE)\n"
                "↳ Crítico natural (20) dobra os dados de dano!\n"
                "`/combate` — Painel com seu status e todos os inimigos ativos"
            ),
            inline=False
        )

        embed.add_field(
            name="🎲 Dados",
            value=(
                "`/rolar <atributo ou perícia>` — Rola 1d20 com bônus automático da ficha\n"
                "↳ Ex: `/rolar Investigação` ou `/rolar Força`\n"
                "↳ Perícias treinadas ganham **+5** automaticamente\n"
                "↳ Parâmetro `bonus` para modificadores extras\n\n"
                "`/dado <fórmula>` — Rola qualquer dado livremente\n"
                "↳ Ex: `/dado 2d6`, `/dado 1d8+3`, `/dado 3d4-1`"
            ),
            inline=False
        )

        embed.add_field(
            name="💡 Dicas de Jogo",
            value=(
                "• Quando o Mestre pedir um teste, use `/rolar` com o atributo/perícia indicado\n"
                "• **1-9** Falha • **10-14** Sucesso Parcial • **15-19** Sucesso • **20** Crítico!\n"
                "• Suas ações influenciam a história — seja criativo!\n"
                "• Cuide do seu PV, PE e Sanidade"
            ),
            inline=False
        )

        embed.set_footer(text=FOOTER_TEXT)
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot):
    await bot.add_cog(UtilCog(bot))
