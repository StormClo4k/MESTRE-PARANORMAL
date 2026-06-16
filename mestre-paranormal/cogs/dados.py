"""
Cog de dados — comando /rolar para testes de atributos e perícias
Calcula bônus automaticamente com base na ficha do personagem
"""
import discord
from discord import app_commands
from discord.ext import commands
import random
import database
from config import COR_EMBED, FOOTER_TEXT

# ─── MAPEAMENTO: PERÍCIA → ATRIBUTO BASE ──────────────────────────────────────

ATRIBUTO_POR_PERICIA = {
    # Combatente
    "Atletismo":       "Força",
    "Luta":            "Força",
    "Pontaria":        "Agilidade",
    "Resistência":     "Vigor",
    "Reflexos":        "Agilidade",
    "Intimidação":     "Presença",
    "Sobrevivência":   "Intelecto",
    "Táticas":         "Intelecto",
    # Especialista
    "Furtividade":     "Agilidade",
    "Tecnologia":      "Intelecto",
    "Medicina":        "Intelecto",
    "Enganação":       "Presença",
    "Investigação":    "Intelecto",
    "Percepção":       "Intelecto",
    "Pilotagem":       "Agilidade",
    "Criminologia":    "Intelecto",
    # Ocultista
    "Ocultismo":       "Intelecto",
    "Rituais":         "Presença",
    "Misticismo":      "Presença",
    "Intuição":        "Presença",
    "Persuasão":       "Presença",
    "Lore Paranormal": "Intelecto",
    "Adivinhação":     "Presença",
    "Canalização":     "Presença",
    # Perícias de Origem
    "Ciências":        "Intelecto",
    "Humanidades":     "Intelecto",
    "Idiomas":         "Intelecto",
    "Artes":           "Presença",
    "Empatia":         "Presença",
    "Ladinagem":       "Agilidade",
    "Finanças":        "Intelecto",
    "Liderança":       "Presença",
    "Etiqueta":        "Presença",
    "Ofícios":         "Força",
}

# Todos os atributos disponíveis para seleção direta
ATRIBUTOS = ["Agilidade", "Força", "Intelecto", "Presença", "Vigor"]

# Todas as opções válidas para autocomplete
OPCOES_VALIDAS = sorted(ATRIBUTOS + list(ATRIBUTO_POR_PERICIA.keys()))

# ─── INTERPRETAÇÃO DO RESULTADO ───────────────────────────────────────────────

def interpretar_resultado(total: int, dado: int) -> tuple[str, str, int]:
    """
    Retorna (nível, descrição narrativa, cor) com base no total do teste.
    dado = valor bruto do d20 (para detectar fumble/crítico natural)
    """
    if dado == 1:
        return (
            "💀 Falha Crítica!",
            "O destino conspirou contra você. Algo saiu terrivelmente errado...",
            0x2C2C2C
        )
    if dado == 20:
        return (
            "⚡ Sucesso Crítico!",
            "Uma performance lendária! Você supera todos os obstáculos com maestria.",
            0xFFD700
        )
    if total <= 9:
        return (
            "❌ Falha",
            "A adversidade vence por ora. As consequências se aproximam.",
            0x8B0000
        )
    if total <= 14:
        return (
            "⚠️ Sucesso Parcial",
            "Você consegue, mas a um custo. O Mestre decide a complicação.",
            0xFF8C00
        )
    if total <= 19:
        return (
            "✅ Sucesso",
            "Sua habilidade prevalece. O objetivo é alcançado.",
            0x228B22
        )
    # total >= 20 (não foi 20 natural)
    return (
        "🌟 Sucesso Pleno",
        "Execução impecável — superou as expectativas com folga.",
        0x00CED1
    )


def montar_embed_rolagem(
    nome_personagem: str,
    teste: str,
    dado_bruto: int,
    bonus_atrib: int,
    bonus_pericia: int,
    bonus_extra: int,
    atributo_base: str,
    treinada: bool,
) -> discord.Embed:
    """Monta o embed visual da rolagem"""
    total = dado_bruto + bonus_atrib + bonus_pericia + bonus_extra
    nivel, descricao, cor = interpretar_resultado(total, dado_bruto)

    embed = discord.Embed(title=f"🎲 Teste de {teste}", color=cor)

    # Linha da rolagem
    partes = [f"**1d20** → `{dado_bruto}`"]
    if bonus_atrib:
        partes.append(f"**{atributo_base}** `+{bonus_atrib}`")
    if bonus_pericia:
        partes.append(f"**Treinada** `+{bonus_pericia}`")
    if bonus_extra > 0:
        partes.append(f"**Bônus** `+{bonus_extra}`")
    elif bonus_extra < 0:
        partes.append(f"**Penalidade** `{bonus_extra}`")

    embed.add_field(
        name="📊 Cálculo",
        value=" + ".join(partes).replace("+ +", "+ ").replace("+ -", "- "),
        inline=False
    )

    # Total em destaque
    embed.add_field(name="🔢 Total", value=f"## **{total}**", inline=True)
    embed.add_field(name="📋 Resultado", value=nivel, inline=True)

    embed.add_field(name="📖 Narrativa", value=f"*{descricao}*", inline=False)

    # Rodapé com detalhes
    detalhes = [f"Rolado por **{nome_personagem}**"]
    if treinada:
        detalhes.append("✦ Perícia treinada (+5)")
    embed.set_footer(text=f"{FOOTER_TEXT} | " + " • ".join(detalhes))

    return embed


# ─── COG ─────────────────────────────────────────────────────────────────────

class DadosCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def _autocomplete_teste(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        """Autocomplete para o campo 'teste' — filtra atributos e perícias"""
        # Prioriza as perícias treinadas do personagem se estiver logado
        ficha = await database.obter_personagem(str(interaction.user.id))
        pericias_treinadas = ficha.get("pericias", []) if ficha else []

        # Monta lista priorizando treinadas (marcadas com ★)
        opcoes: list[app_commands.Choice[str]] = []
        current_lower = current.lower()

        # Primeiro: treinadas que batem com o filtro
        for p in pericias_treinadas:
            if current_lower in p.lower() and len(opcoes) < 10:
                opcoes.append(app_commands.Choice(name=f"★ {p} (treinada)", value=p))

        # Depois: atributos
        for a in ATRIBUTOS:
            if current_lower in a.lower() and len(opcoes) < 20:
                if not any(c.value == a for c in opcoes):
                    opcoes.append(app_commands.Choice(name=a, value=a))

        # Por último: perícias gerais
        for p in sorted(ATRIBUTO_POR_PERICIA.keys()):
            if current_lower in p.lower() and len(opcoes) < 25:
                if not any(c.value == p for c in opcoes):
                    opcoes.append(app_commands.Choice(name=p, value=p))

        return opcoes[:25]

    @app_commands.command(
        name="rolar",
        description="Rola 1d20 para um teste de atributo ou perícia com bônus automático"
    )
    @app_commands.describe(
        teste="Atributo ou perícia a testar (ex: Agilidade, Investigação, Luta)",
        bonus="Bônus ou penalidade manual adicional (ex: 2 ou -1)"
    )
    @app_commands.autocomplete(teste=_autocomplete_teste)
    async def rolar(
        self,
        interaction: discord.Interaction,
        teste: str,
        bonus: int = 0
    ):
        """Rola 1d20 e calcula o resultado do teste com base na ficha"""
        # Normaliza a entrada
        teste = teste.strip()
        teste_titulo = teste.title()

        # Tenta encontrar correspondência exata (case-insensitive)
        teste_normalizado = None
        for opcao in OPCOES_VALIDAS:
            if opcao.lower() == teste.lower():
                teste_normalizado = opcao
                break

        if not teste_normalizado:
            # Tenta correspondência parcial
            matches = [o for o in OPCOES_VALIDAS if teste.lower() in o.lower()]
            if len(matches) == 1:
                teste_normalizado = matches[0]
            elif len(matches) > 1:
                await interaction.response.send_message(
                    embed=discord.Embed(
                        title="❓ Qual teste?",
                        description=(
                            f"Encontrei várias opções para **{teste}**:\n"
                            + "\n".join(f"• {m}" for m in matches[:10])
                            + "\n\nDigite o nome completo."
                        ),
                        color=COR_EMBED
                    ).set_footer(text=FOOTER_TEXT),
                    ephemeral=True
                )
                return
            else:
                await interaction.response.send_message(
                    embed=discord.Embed(
                        title="❌ Teste Não Reconhecido",
                        description=(
                            f"**{teste}** não é um atributo ou perícia válido.\n\n"
                            "**Atributos:** Agilidade, Força, Intelecto, Presença, Vigor\n"
                            "**Perícias:** use `/rolar` e consulte a lista de autocomplete."
                        ),
                        color=COR_EMBED
                    ).set_footer(text=FOOTER_TEXT),
                    ephemeral=True
                )
                return

        # Obtém a ficha do personagem (opcional — rola mesmo sem ficha)
        ficha = await database.obter_personagem(str(interaction.user.id))

        # Determina o atributo base e o bônus
        bonus_atrib = 0
        bonus_pericia = 0
        atributo_base = teste_normalizado
        treinada = False
        nome_personagem = interaction.user.display_name

        if ficha:
            nome_personagem = ficha["nome"]
            atributos = ficha.get("atributos", {})
            pericias = ficha.get("pericias", [])

            if teste_normalizado in ATRIBUTOS:
                # Teste direto de atributo
                bonus_atrib = atributos.get(teste_normalizado, 0)

            elif teste_normalizado in ATRIBUTO_POR_PERICIA:
                # Teste de perícia — pega o atributo correspondente
                atributo_base = ATRIBUTO_POR_PERICIA[teste_normalizado]
                bonus_atrib = atributos.get(atributo_base, 0)
                # Verifica se a perícia é treinada
                treinada = teste_normalizado in pericias
                if treinada:
                    bonus_pericia = 5  # Bônus de perícia treinada

        # Rola o dado
        dado_bruto = random.randint(1, 20)

        # Monta e envia o embed
        embed = montar_embed_rolagem(
            nome_personagem=nome_personagem,
            teste=teste_normalizado,
            dado_bruto=dado_bruto,
            bonus_atrib=bonus_atrib,
            bonus_pericia=bonus_pericia,
            bonus_extra=bonus,
            atributo_base=atributo_base,
            treinada=treinada,
        )

        await interaction.response.send_message(embed=embed)

    @app_commands.command(
        name="dado",
        description="Rola qualquer dado livremente (ex: 2d6, 1d8, 3d4)"
    )
    @app_commands.describe(
        formula="Fórmula de dados no formato NdX (ex: 2d6, 1d12, 3d4+2)"
    )
    async def dado(self, interaction: discord.Interaction, formula: str):
        """Rola dados customizados no formato NdX ou NdX+Y"""
        import re
        formula = formula.strip().lower().replace(" ", "")

        # Parseia o formato NdX+Y ou NdX-Y ou NdX
        match = re.fullmatch(r"(\d+)d(\d+)([+-]\d+)?", formula)
        if not match:
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="❌ Fórmula Inválida",
                    description=(
                        "Use o formato `NdX` ou `NdX+Y`.\n"
                        "Exemplos: `2d6`, `1d8`, `3d4+2`, `1d12-1`"
                    ),
                    color=COR_EMBED
                ).set_footer(text=FOOTER_TEXT),
                ephemeral=True
            )
            return

        quantidade = int(match.group(1))
        faces = int(match.group(2))
        modificador = int(match.group(3)) if match.group(3) else 0

        # Limites razoáveis
        if quantidade > 20 or faces > 100:
            await interaction.response.send_message(
                "❌ Limite: máximo 20 dados de até 100 faces.", ephemeral=True
            )
            return
        if quantidade < 1 or faces < 2:
            await interaction.response.send_message(
                "❌ Mínimo: 1 dado com pelo menos 2 faces.", ephemeral=True
            )
            return

        # Rola os dados
        resultados = [random.randint(1, faces) for _ in range(quantidade)]
        soma = sum(resultados) + modificador

        # Monta embed
        embed = discord.Embed(
            title=f"🎲 {formula.upper()}",
            color=COR_EMBED
        )

        if quantidade == 1:
            embed.add_field(name="Resultado", value=f"## **{soma}**", inline=False)
        else:
            embed.add_field(
                name=f"Dados ({quantidade}d{faces})",
                value=" + ".join(f"`{r}`" for r in resultados),
                inline=False
            )
            if modificador != 0:
                sinal = "+" if modificador > 0 else ""
                embed.add_field(
                    name="Cálculo",
                    value=f"{sum(resultados)} {sinal}{modificador} = **{soma}**",
                    inline=False
                )
            else:
                embed.add_field(name="Total", value=f"## **{soma}**", inline=False)

        embed.set_footer(text=FOOTER_TEXT)
        await interaction.response.send_message(embed=embed)


async def setup(bot):
    await bot.add_cog(DadosCog(bot))
