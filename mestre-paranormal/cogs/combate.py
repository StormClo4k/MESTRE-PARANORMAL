"""
Cog de combate — sistema de batalha com rastreamento de inimigos e cálculo automático de dano
Comandos: /inimigo, /atacar, /combate
"""
import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional
import random
import database
from config import COR_EMBED, FOOTER_TEXT

# ─── TABELAS DE COMBATE ───────────────────────────────────────────────────────

# Dados de dano por tipo de ataque e classe
# (dados_count, dado_faces, atributo_bônus)
DANO_POR_CLASSE = {
    "Combatente": {
        "Corpo a Corpo": (1, 8, "Força"),
        "Distância":     (1, 6, "Agilidade"),
        "Habilidade":    (1, 6, "Presença"),    # custa 1 PE
    },
    "Especialista": {
        "Corpo a Corpo": (1, 6, "Força"),
        "Distância":     (1, 8, "Agilidade"),   # especialistas são melhores à distância
        "Habilidade":    (1, 6, "Intelecto"),   # custa 1 PE
    },
    "Ocultista": {
        "Corpo a Corpo": (1, 4, "Força"),
        "Distância":     (1, 4, "Agilidade"),
        "Habilidade":    (2, 6, "Presença"),    # poder arcano — custa 2 PE
    },
}

# Atributo usado para acertar o ataque por tipo
ACERTO_POR_TIPO = {
    "Corpo a Corpo": "Força",
    "Distância":     "Agilidade",
    "Habilidade":    "Presença",
}

# Limite de CD para acertar (o inimigo tem "defesa" implícita)
CD_ACERTO_BASE = 12

# Emojis de barra de vida
def _barra_vida(atual: int, maximo: int, tamanho: int = 10) -> str:
    cheio = int((atual / maximo) * tamanho) if maximo > 0 else 0
    return "█" * cheio + "░" * (tamanho - cheio)


def _cor_vida(atual: int, maximo: int) -> int:
    pct = atual / maximo if maximo > 0 else 0
    if pct > 0.5:
        return 0x228B22   # verde
    if pct > 0.25:
        return 0xFF8C00   # laranja
    return 0x8B0000       # vermelho


# ─── AUTOCOMPLETE ─────────────────────────────────────────────────────────────

async def _autocomplete_inimigo(
    interaction: discord.Interaction, current: str
) -> list[app_commands.Choice[str]]:
    """Lista inimigos ativos da aventura atual para autocomplete"""
    aventura = await database.obter_aventura_ativa(str(interaction.user.id))
    if not aventura:
        return []
    inimigos = await database.listar_inimigos_ativos(aventura["id"])
    return [
        app_commands.Choice(
            name=f"{i['nome']} [{i['pv_atual']}/{i['pv_max']} PV]",
            value=str(i["id"])
        )
        for i in inimigos
        if current.lower() in i["nome"].lower()
    ][:25]


# ─── COG ─────────────────────────────────────────────────────────────────────

class CombateCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def _embed(self, titulo: str, descricao: str, cor: int = COR_EMBED) -> discord.Embed:
        embed = discord.Embed(title=titulo, description=descricao, color=cor)
        embed.set_footer(text=FOOTER_TEXT)
        return embed

    def _requer_aventura_e_ficha(self, ficha, aventura) -> Optional[str]:
        if not ficha:
            return "❌ Você não tem ficha. Use `/ficha` para criar seu personagem."
        if not aventura or aventura["status"] != "ativa":
            return "❌ Você não está em uma aventura ativa. Use `/aventura` para começar."
        return None

    # ── /inimigo ──────────────────────────────────────────────────────────────

    @app_commands.command(
        name="inimigo",
        description="Registra um inimigo no combate atual para rastrear seus PV"
    )
    @app_commands.describe(
        nome="Nome ou tipo do inimigo (ex: Cultista, Sombra, Híbrido Paranormal)",
        pv="Pontos de Vida do inimigo",
        descricao="Descrição opcional (aparência, comportamento)"
    )
    async def inimigo(
        self,
        interaction: discord.Interaction,
        nome: str,
        pv: app_commands.Range[int, 1, 9999],
        descricao: str = ""
    ):
        """Registra um inimigo para rastreamento de PV durante o combate"""
        ficha = await database.obter_personagem(str(interaction.user.id))
        aventura = await database.obter_aventura_ativa(str(interaction.user.id))

        erro = self._requer_aventura_e_ficha(ficha, aventura)
        if erro:
            await interaction.response.send_message(
                embed=self._embed("❌ Ação Inválida", erro), ephemeral=True
            )
            return

        inimigo_id = await database.registrar_inimigo(
            aventura["id"], nome.strip(), pv, descricao.strip()
        )

        embed = discord.Embed(
            title="⚔️ Inimigo Registrado!",
            color=0x8B0000
        )
        embed.add_field(name="👹 Nome", value=f"**{nome}**", inline=True)
        embed.add_field(name="❤️ PV", value=f"`{_barra_vida(pv, pv)}` {pv}/{pv}", inline=True)
        embed.add_field(name="🆔 ID de Combate", value=f"`#{inimigo_id}`", inline=True)
        if descricao:
            embed.add_field(name="📋 Descrição", value=descricao, inline=False)
        embed.add_field(
            name="💡 Como atacar",
            value=f"Use `/atacar` e selecione **{nome}** na lista.",
            inline=False
        )
        embed.set_footer(text=FOOTER_TEXT)
        await interaction.response.send_message(embed=embed)

    # ── /atacar ───────────────────────────────────────────────────────────────

    @app_commands.command(
        name="atacar",
        description="Ataca um inimigo — calcula acerto e dano automaticamente pela sua classe"
    )
    @app_commands.describe(
        alvo="ID ou nome do inimigo (use o autocomplete)",
        tipo="Tipo de ataque"
    )
    @app_commands.choices(tipo=[
        app_commands.Choice(name="⚔️ Corpo a Corpo (Força)", value="Corpo a Corpo"),
        app_commands.Choice(name="🏹 Distância (Agilidade)", value="Distância"),
        app_commands.Choice(name="✨ Habilidade Paranormal (Presença / custa PE)", value="Habilidade"),
    ])
    @app_commands.autocomplete(alvo=_autocomplete_inimigo)
    async def atacar(
        self,
        interaction: discord.Interaction,
        alvo: str,
        tipo: str = "Corpo a Corpo"
    ):
        """Executa um ataque contra um inimigo rastreado"""
        ficha = await database.obter_personagem(str(interaction.user.id))
        aventura = await database.obter_aventura_ativa(str(interaction.user.id))

        erro = self._requer_aventura_e_ficha(ficha, aventura)
        if erro:
            await interaction.response.send_message(
                embed=self._embed("❌ Ação Inválida", erro), ephemeral=True
            )
            return

        # Resolve o alvo — pode vir como ID (do autocomplete) ou nome parcial
        inimigo = None
        if alvo.isdigit():
            inimigo = await database.obter_inimigo(int(alvo))
            # Confirma que pertence à aventura e está vivo
            if inimigo and (inimigo["aventura_id"] != aventura["id"] or inimigo["derrotado"]):
                inimigo = None
        
        if not inimigo:
            # Tenta buscar por nome parcial
            ativos = await database.listar_inimigos_ativos(aventura["id"])
            matches = [i for i in ativos if alvo.lower() in i["nome"].lower()]
            if len(matches) == 1:
                inimigo = matches[0]
            elif len(matches) > 1:
                nomes = "\n".join(f"• {i['nome']} (`#{i['id']}`)" for i in matches)
                await interaction.response.send_message(
                    embed=self._embed(
                        "❓ Qual inimigo?",
                        f"Encontrei mais de um para **{alvo}**:\n{nomes}\n\nUse o ID específico."
                    ),
                    ephemeral=True
                )
                return
            else:
                ativos_lista = await database.listar_inimigos_ativos(aventura["id"])
                if not ativos_lista:
                    await interaction.response.send_message(
                        embed=self._embed(
                            "❌ Nenhum Inimigo Registrado",
                            "Não há inimigos ativos. Use `/inimigo` para registrar um adversário."
                        ),
                        ephemeral=True
                    )
                else:
                    lista = "\n".join(f"• {i['nome']} (`#{i['id']}`)" for i in ativos_lista)
                    await interaction.response.send_message(
                        embed=self._embed(
                            "❌ Alvo Não Encontrado",
                            f"Inimigos disponíveis:\n{lista}"
                        ),
                        ephemeral=True
                    )
                return

        atributos = ficha["atributos"]
        classe = ficha["classe"]

        # ── Rolagem de Acerto ─────────────────────────────────────────────────
        atrib_acerto = ACERTO_POR_TIPO[tipo]
        bonus_acerto = atributos.get(atrib_acerto, 0)
        dado_acerto = random.randint(1, 20)
        total_acerto = dado_acerto + bonus_acerto

        # ── Verifica custo de PE para Habilidade ──────────────────────────────
        custo_pe = 0
        if tipo == "Habilidade":
            custo_pe = 2 if classe == "Ocultista" else 1
            if ficha["pe_atual"] < custo_pe:
                await interaction.response.send_message(
                    embed=self._embed(
                        "💙 PE Insuficiente",
                        f"Você precisa de **{custo_pe} PE** para usar uma habilidade paranormal, "
                        f"mas só tem **{ficha['pe_atual']} PE** restante.\n"
                        "Use um ataque Corpo a Corpo ou Distância."
                    ),
                    ephemeral=True
                )
                return

        # ── Monta embed do ataque ─────────────────────────────────────────────
        acertou = total_acerto >= CD_ACERTO_BASE or dado_acerto == 20
        critico = dado_acerto == 20
        fumble = dado_acerto == 1

        embed = discord.Embed(color=COR_EMBED)
        embed.set_author(name=f"⚔️ {ficha['nome']} ataca {inimigo['nome']}")

        # Linha de acerto
        acerto_txt = (
            f"1d20 `{dado_acerto}` + {atrib_acerto} `{bonus_acerto}` = **{total_acerto}**"
            f" (CD {CD_ACERTO_BASE})"
        )
        embed.add_field(name="🎯 Rolagem de Acerto", value=acerto_txt, inline=False)

        if fumble and not critico:
            embed.add_field(
                name="💀 FUMBLE! — 1 natural",
                value="*O ataque vai completamente errado — algo ruim acontece...*",
                inline=False
            )
            embed.color = 0x2C2C2C
        elif acertou:
            # ── Rolagem de Dano ───────────────────────────────────────────────
            n_dados, faces, atrib_dano = DANO_POR_CLASSE[classe][tipo]
            bonus_dano = atributos.get(atrib_dano, 0)

            if critico:
                # Crítico dobra os dados de dano
                rolls = [random.randint(1, faces) for _ in range(n_dados * 2)]
                embed.add_field(
                    name="⚡ ATAQUE CRÍTICO! — 20 natural",
                    value="*Golpe devastador! Dano dobrado!*",
                    inline=False
                )
            else:
                rolls = [random.randint(1, faces) for _ in range(n_dados)]

            soma_rolls = sum(rolls)
            dano_total = max(1, soma_rolls + bonus_dano)

            rolls_txt = " + ".join(f"`{r}`" for r in rolls)
            if len(rolls) > 1:
                dano_txt = f"{rolls_txt} + {atrib_dano} `{bonus_dano}` = **{dano_total} de dano**"
            else:
                dano_txt = f"1d{faces} `{rolls[0]}` + {atrib_dano} `{bonus_dano}` = **{dano_total} de dano**"
            embed.add_field(name="💥 Dano", value=dano_txt, inline=False)

            # Aplica dano no banco
            inimigo_atualizado = await database.aplicar_dano_inimigo(inimigo["id"], dano_total)

            pv_antes = inimigo["pv_atual"]
            pv_depois = inimigo_atualizado["pv_atual"]
            pv_max = inimigo_atualizado["pv_max"]

            # Status do inimigo
            if inimigo_atualizado["derrotado"]:
                embed.add_field(
                    name=f"💀 {inimigo['nome']} foi derrotado!",
                    value=f"~~{pv_antes} PV~~ → **0 PV** — Eliminado do combate.",
                    inline=False
                )
                embed.color = 0xFFD700
            else:
                barra = _barra_vida(pv_depois, pv_max)
                embed.add_field(
                    name=f"❤️ {inimigo['nome']}",
                    value=f"`{barra}` {pv_antes} → **{pv_depois}/{pv_max} PV**",
                    inline=False
                )
                embed.color = _cor_vida(pv_depois, pv_max)

            # Desconta PE se foi habilidade
            if custo_pe > 0:
                novo_pe = max(0, ficha["pe_atual"] - custo_pe)
                await database.atualizar_status_personagem(
                    str(interaction.user.id),
                    ficha["pv_atual"], novo_pe, ficha["san_atual"]
                )
                embed.add_field(
                    name="🔵 PE Consumido",
                    value=f"{ficha['pe_atual']} → **{novo_pe}/{ficha['pe_max']} PE**",
                    inline=True
                )

            # Status do personagem após o ataque
            embed.add_field(
                name=f"💪 {ficha['nome']}",
                value=(
                    f"❤️ {ficha['pv_atual']}/{ficha['pv_max']} PV | "
                    f"🔵 {ficha.get('pe_atual', ficha['pe_max'])}/{ficha['pe_max']} PE"
                ),
                inline=True
            )

        else:
            embed.add_field(
                name="❌ Ataque Errou!",
                value=f"*{total_acerto} não foi suficiente. O inimigo esquivou ou bloqueou.*",
                inline=False
            )
            embed.color = 0x555555

        # Tipo de ataque no footer
        icones = {"Corpo a Corpo": "⚔️", "Distância": "🏹", "Habilidade": "✨"}
        embed.set_footer(
            text=f"{FOOTER_TEXT} | {icones[tipo]} {tipo} | CD de Acerto: {CD_ACERTO_BASE}"
        )
        await interaction.response.send_message(embed=embed)

    # ── /combate ──────────────────────────────────────────────────────────────

    @app_commands.command(
        name="combate",
        description="Exibe o status do combate atual — seus PV e todos os inimigos rastreados"
    )
    async def combate(self, interaction: discord.Interaction):
        """Mostra painel de combate com personagem e todos os inimigos registrados"""
        ficha = await database.obter_personagem(str(interaction.user.id))
        aventura = await database.obter_aventura_ativa(str(interaction.user.id))

        if not ficha:
            await interaction.response.send_message(
                embed=self._embed("❌ Sem Ficha", "Use `/ficha` para criar seu personagem."),
                ephemeral=True
            )
            return

        embed = discord.Embed(title="⚔️ Painel de Combate", color=COR_EMBED)
        embed.set_thumbnail(url=interaction.user.display_avatar.url)

        # Status do personagem
        pv_barra = _barra_vida(ficha["pv_atual"], ficha["pv_max"])
        pe_barra = _barra_vida(ficha["pe_atual"], ficha["pe_max"])
        san_barra = _barra_vida(ficha["san_atual"], ficha["san_max"])

        embed.add_field(
            name=f"🧑 {ficha['nome']} — {ficha['classe']}",
            value=(
                f"❤️ `{pv_barra}` {ficha['pv_atual']}/{ficha['pv_max']} PV\n"
                f"🔵 `{pe_barra}` {ficha['pe_atual']}/{ficha['pe_max']} PE\n"
                f"🧠 `{san_barra}` {ficha['san_atual']}/{ficha['san_max']} SAN"
            ),
            inline=False
        )

        # Inimigos da aventura
        if not aventura:
            embed.add_field(
                name="👹 Inimigos",
                value="*Nenhuma aventura ativa. Use `/aventura` para começar.*",
                inline=False
            )
        else:
            todos = await database.listar_todos_inimigos(aventura["id"])

            if not todos:
                embed.add_field(
                    name="👹 Inimigos",
                    value="*Nenhum inimigo registrado. Use `/inimigo` para adicionar.*",
                    inline=False
                )
            else:
                ativos = [i for i in todos if not i["derrotado"]]
                derrotados = [i for i in todos if i["derrotado"]]

                if ativos:
                    linhas = []
                    for i in ativos:
                        barra = _barra_vida(i["pv_atual"], i["pv_max"])
                        pct = int(i["pv_atual"] / i["pv_max"] * 100) if i["pv_max"] > 0 else 0
                        linhas.append(
                            f"**{i['nome']}** `#{i['id']}`\n"
                            f"❤️ `{barra}` {i['pv_atual']}/{i['pv_max']} PV ({pct}%)"
                        )
                    embed.add_field(
                        name=f"👹 Inimigos Ativos ({len(ativos)})",
                        value="\n\n".join(linhas),
                        inline=False
                    )

                if derrotados:
                    embed.add_field(
                        name=f"💀 Derrotados ({len(derrotados)})",
                        value="\n".join(f"~~{i['nome']}~~" for i in derrotados),
                        inline=False
                    )

            embed.add_field(
                name="🗺️ Aventura",
                value=f"**{aventura['titulo']}** — {aventura['status'].capitalize()}",
                inline=False
            )

        embed.set_footer(text=f"{FOOTER_TEXT} | Use /atacar para atacar • /inimigo para registrar")
        await interaction.response.send_message(embed=embed)


async def setup(bot):
    await bot.add_cog(CombateCog(bot))
