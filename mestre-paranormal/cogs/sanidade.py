"""
Cog de sanidade — rastreamento de Sanidade com eventos de choque narrados por Gemini
Comandos: /san, /san dano, /san recuperar, /san crise
"""
import discord
from discord import app_commands
from discord.ext import commands
from google import genai
from google.genai import types
import database
from config import COR_EMBED, FOOTER_TEXT, GEMINI_API_KEY, GEMINI_MODEL

_gemini_client = genai.Client(api_key=GEMINI_API_KEY)

# ─── LIMIARES DE SANIDADE ────────────────────────────────────────────────────
#
# Em Ordem Paranormal, a Sanidade representa o contato do personagem com o
# Outro Lado. Conforme cai, sintomas progressivos surgem.
#
# Limiar   | % SAN  | Estado          | Sintomas
# ─────────|────────|─────────────────|──────────────────────────────────────
#  Estável |  >75%  | Estável         | Sem efeitos
#  Abalado |  >50%  | Abalado         | Tremores, pesadelos, paranoia leve
#  Perturb |  >25%  | Perturbado      | Alucinações, fobias, compulsões
#  Trauma  |   >0%  | Traumatizado    | Dissociação, visões constantes
#  Colapso |    0   | Em Colapso 💀  | Crise completa — risco de possuição

LIMIARES = [
    (0.75, "Abalado",       0xFFAA00, "⚠️"),
    (0.50, "Perturbado",    0xFF6600, "🌀"),
    (0.25, "Traumatizado",  0xCC0000, "💀"),
    (0.00, "Em Colapso",   0x330000, "☠️"),
]

ESTADOS_SAN = {
    "Estável":     {"cor": 0x2ECC71, "icone": "✅", "barra_char": "█"},
    "Abalado":     {"cor": 0xFFAA00, "icone": "⚠️",  "barra_char": "▓"},
    "Perturbado":  {"cor": 0xFF6600, "icone": "🌀",  "barra_char": "▒"},
    "Traumatizado":{"cor": 0xCC0000, "icone": "💀",  "barra_char": "░"},
    "Em Colapso":  {"cor": 0x330000, "icone": "☠️",  "barra_char": "·"},
}

# Sintomas associados a cada estado — usados no prompt do Gemini
SINTOMAS = {
    "Abalado": (
        "O personagem sofre de tremores leves, pesadelos e paranoia moderada. "
        "Começa a questionar o que é real. Sons e sombras parecem suspeitos."
    ),
    "Perturbado": (
        "Alucinações visuais e auditivas frequentes. Fobias específicas se desenvolvem. "
        "Compulsões estranhas emergem. Dificuldade em confiar em outras pessoas."
    ),
    "Traumatizado": (
        "Dissociação severa. Visões do Outro Lado são constantes. "
        "O personagem mal consegue distinguir realidade de pesadelo. "
        "Pode agir de forma imprevisível sob pressão."
    ),
    "Em Colapso": (
        "COLAPSO TOTAL DE SANIDADE. O véu entre o personagem e o Outro Lado se rasgou. "
        "O personagem está à beira da possessão ou loucura permanente. "
        "Uma cena de horror puro e devastador se desenrola."
    ),
}

# Eventos de choque por estado — o Gemini usa isso como base
EVENTOS_CHOQUE = {
    "Abalado": [
        "O personagem vê algo pelo canto do olho — uma figura que desaparece quando olha de frente",
        "Um frio súbito passa pela espinha. As paredes parecem pulsar levemente",
        "A voz de alguém morto sussurra o nome do personagem",
        "Por um instante, todos os rostos ao redor parecem deformados e ameaçadores",
    ],
    "Perturbado": [
        "O personagem vê criaturas impossíveis rastejando pelo teto — ninguém mais parece notá-las",
        "As mãos do personagem parecem se dissolver por alguns segundos aterrorizantes",
        "Uma voz interna começa a sussurrar segredos que não deveriam ser conhecidos",
        "O personagem sente que algo está dentro da sua cabeça, olhando para fora",
    ],
    "Traumatizado": [
        "O personagem tem uma visão de sua própria morte — detalhada, vívida, inevitável",
        "Por vários minutos agonizantes, o personagem não consegue distinguir memória de realidade",
        "Uma entidade impossível olha diretamente para o personagem — só ele pode vê-la",
        "O personagem revive um momento traumático passado com intensidade perturbadora",
    ],
    "Em Colapso": [
        "O Outro Lado se abre diante do personagem — ele vê o verdadeiro horror por trás da realidade",
        "A mente do personagem se fragmenta — ele se torna temporariamente outra pessoa",
        "Uma entidade poderosa nota o personagem e sorri — ele sente que nunca mais estará seguro",
    ],
}

import random


def _calcular_estado(san_atual: int, san_max: int) -> str:
    """Determina o estado psicológico com base no % de SAN restante"""
    if san_max == 0:
        return "Em Colapso"
    pct = san_atual / san_max
    if pct > 0.75:
        return "Estável"
    if pct > 0.50:
        return "Abalado"
    if pct > 0.25:
        return "Perturbado"
    if pct > 0:
        return "Traumatizado"
    return "Em Colapso"


def _barra_san(san_atual: int, san_max: int, tamanho: int = 20) -> str:
    """Gera barra visual de sanidade com caracteres progressivos"""
    if san_max == 0:
        return "·" * tamanho
    estado = _calcular_estado(san_atual, san_max)
    char = ESTADOS_SAN[estado]["barra_char"]
    preenchido = round((san_atual / san_max) * tamanho)
    return char * preenchido + "░" * (tamanho - preenchido)


def _limiares_cruzados(san_antes: int, san_depois: int, san_max: int) -> list[str]:
    """
    Retorna lista de estados cujos limiares foram cruzados entre san_antes e san_depois.
    Usado para disparar eventos de choque ao cair de threshold.
    """
    if san_max == 0 or san_depois >= san_antes:
        return []
    cruzados = []
    for pct, nome, _, _ in LIMIARES:
        ponto = round(pct * san_max)
        if san_antes > ponto >= san_depois:
            cruzados.append(nome)
    return cruzados


async def _narrar_choque(
    ficha: dict,
    estado_novo: str,
    causa: str,
    historico_resumo: str
) -> str:
    """Pede ao Gemini para narrar um evento de choque de sanidade"""
    evento = random.choice(EVENTOS_CHOQUE.get(estado_novo, EVENTOS_CHOQUE["Abalado"]))
    sintomas = SINTOMAS.get(estado_novo, "")

    prompt = f"""O personagem {ficha['nome']} ({ficha['classe']}, NEX {ficha['nex']}%) acabou de {causa} e teve um colapso de sanidade.

Estado psicológico atual: **{estado_novo}**
SAN atual: {ficha['san_atual']}/{ficha['san_max']}
Sintomas do estado: {sintomas}

Ponto de partida para a cena de choque: "{evento}"

Contexto da aventura (últimas cenas):
{historico_resumo if historico_resumo else "(aventura não iniciada)"}

Narre em 3-4 parágrafos INTENSOS e viscerais:
1. O gatilho do colapso (o que o personagem percebeu/sentiu)
2. A experiência de horror subjetivo (visões, sons, sensações impossíveis)
3. O retorno à realidade — e o rastro de trauma que fica

Use segunda pessoa ("Você sente...", "Seus olhos...") para máxima imersão.
Mantenha o terror psicológico — sem gore gratuito, mas com impacto emocional devastador.
Seja breve, denso e aterrorizante."""

    system_prompt = (
        "Você é o Mestre de Ordem Paranormal. Narre eventos de horror psicológico "
        "em português brasileiro. Nunca quebre a imersão."
    )

    try:
        resposta = _gemini_client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.92,
                max_output_tokens=900,
            )
        )
        return resposta.text
    except Exception as e:
        return (
            f"*{ficha['nome']} para abruptamente, os olhos fixos em algo invisível...*\n\n"
            f"*A mente treme. O Outro Lado observa.*\n\n"
            f"*(Erro na narração: {str(e)[:80]})*"
        )


# ─── COG ─────────────────────────────────────────────────────────────────────

class SanidadeCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # ── /san ──────────────────────────────────────────────────────────────────

    san_group = app_commands.Group(
        name="san",
        description="Gerencia e visualiza a Sanidade do personagem"
    )

    @san_group.command(name="ver", description="Exibe o painel de Sanidade do seu personagem")
    async def san_ver(self, interaction: discord.Interaction):
        """Mostra o painel visual de sanidade com estado psicológico"""
        ficha = await database.obter_personagem(str(interaction.user.id))
        if not ficha:
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="❌ Sem Ficha",
                    description="Use `/ficha` para criar seu personagem primeiro.",
                    color=0x8B0000
                ),
                ephemeral=True
            )
            return

        san_a = ficha["san_atual"]
        san_m = ficha["san_max"]
        estado = _calcular_estado(san_a, san_m)
        info = ESTADOS_SAN[estado]
        pct = (san_a / san_m * 100) if san_m else 0

        barra = _barra_san(san_a, san_m)

        embed = discord.Embed(
            title=f"{info['icone']} Sanidade de {ficha['nome']}",
            color=info["cor"]
        )
        embed.set_thumbnail(url=interaction.user.display_avatar.url)

        embed.add_field(
            name="Estado Psicológico",
            value=f"**{estado}** ({pct:.0f}% de sanidade)",
            inline=False
        )
        embed.add_field(
            name="Sanidade",
            value=f"`{barra}`\n**{san_a}/{san_m} SAN**",
            inline=False
        )
        embed.add_field(
            name="🟢 PV",
            value=f"{ficha['pv_atual']}/{ficha['pv_max']}",
            inline=True
        )
        embed.add_field(
            name="🔵 PE",
            value=f"{ficha['pe_atual']}/{ficha['pe_max']}",
            inline=True
        )
        embed.add_field(
            name="🧠 SAN",
            value=f"{san_a}/{san_m}",
            inline=True
        )

        # Descrição do estado atual
        if estado != "Estável":
            embed.add_field(
                name="🩺 Sintomas",
                value=SINTOMAS.get(estado, ""),
                inline=False
            )

        # Indicadores de limiares
        limiares_visuais = []
        for pct_l, nome_l, _, icone_l in LIMIARES:
            ponto = round(pct_l * san_m)
            marcador = "◄ aqui" if san_a == ponto else ""
            status_l = "✓ cruzado" if san_a <= ponto else "○ pendente"
            limiares_visuais.append(
                f"{icone_l} {nome_l} ({ponto} SAN): {status_l} {marcador}"
            )
        embed.add_field(
            name="📊 Limiares",
            value="\n".join(limiares_visuais),
            inline=False
        )

        embed.set_footer(
            text=f"{FOOTER_TEXT} | /san dano • /san recuperar • /san crise"
        )
        await interaction.response.send_message(embed=embed)

    # ── /san dano ─────────────────────────────────────────────────────────────

    @san_group.command(
        name="dano",
        description="Aplica dano de Sanidade — pode disparar evento de choque"
    )
    @app_commands.describe(
        valor="Quantidade de SAN a perder (1–50)",
        causa="O que causou a perda de sanidade (ex: ver um ritual, encontrar um corpo)"
    )
    async def san_dano(
        self,
        interaction: discord.Interaction,
        valor: app_commands.Range[int, 1, 50],
        causa: str = "se deparar com o inexplicável"
    ):
        """Aplica dano de SAN com verificação de limiares e narração de choque"""
        ficha = await database.obter_personagem(str(interaction.user.id))
        if not ficha:
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="❌ Sem Ficha",
                    description="Use `/ficha` primeiro.",
                    color=0x8B0000
                ),
                ephemeral=True
            )
            return

        san_antes = ficha["san_atual"]
        san_max = ficha["san_max"]
        san_depois = max(0, san_antes - valor)

        estado_antes = _calcular_estado(san_antes, san_max)
        estado_depois = _calcular_estado(san_depois, san_max)
        cruzados = _limiares_cruzados(san_antes, san_depois, san_max)

        # Aplica a perda de SAN no banco
        await database.atualizar_status_personagem(
            str(interaction.user.id),
            ficha["pv_atual"],
            ficha["pe_atual"],
            san_depois
        )
        ficha["san_atual"] = san_depois

        info = ESTADOS_SAN[estado_depois]
        pct_depois = (san_depois / san_max * 100) if san_max else 0

        # Embed de confirmação da perda
        embed_dano = discord.Embed(
            title=f"🧠 Sanidade perdida — −{valor} SAN",
            color=info["cor"]
        )
        embed_dano.add_field(
            name="Estado",
            value=(
                f"{info['icone']} **{estado_depois}** ({pct_depois:.0f}%)\n"
                f"`{_barra_san(san_depois, san_max)}`\n"
                f"**{san_depois}/{san_max} SAN**"
            ),
            inline=False
        )

        houve_mudanca = estado_antes != estado_depois
        if houve_mudanca:
            embed_dano.add_field(
                name="⚠️ Novo Estado",
                value=f"~~{estado_antes}~~ → **{estado_depois}**",
                inline=False
            )

        embed_dano.add_field(
            name="Causa",
            value=f"*{causa}*",
            inline=False
        )
        embed_dano.set_footer(text=FOOTER_TEXT)

        # Se cruzou limiar → precisamos narrar; usar defer para tempo extra
        if cruzados or estado_depois == "Em Colapso":
            await interaction.response.defer()

            # Busca contexto da aventura
            aventura = await database.obter_aventura_ativa(str(interaction.user.id))
            historico_resumo = ""
            if aventura and aventura.get("historico"):
                ultimas = aventura["historico"][-6:]
                historico_resumo = "\n".join(
                    f"[{m['role'].upper()}]: {m['content'][:300]}"
                    for m in ultimas
                )

            # Estado mais grave cruzado define o tipo de evento
            estado_choque = cruzados[-1] if cruzados else estado_depois
            narrativa = await _narrar_choque(ficha, estado_choque, causa, historico_resumo)

            await interaction.followup.send(embed=embed_dano)

            # Embed de choque com a narração do Gemini
            embed_choque = discord.Embed(
                title=f"{info['icone']} Colapso de Sanidade — {estado_choque}",
                description=narrativa[:4096],
                color=info["cor"]
            )
            embed_choque.set_footer(
                text=f"{FOOTER_TEXT} | {estado_choque} atingido • SAN {san_depois}/{san_max}"
            )
            await interaction.channel.send(embed=embed_choque)

            # Salva no histórico da aventura
            if aventura:
                await database.adicionar_mensagem_historico(
                    aventura["id"], "user",
                    f"[{ficha['nome']} sofreu colapso de sanidade — {causa}]"
                )
                await database.adicionar_mensagem_historico(
                    aventura["id"], "assistant", narrativa
                )

            # Embed especial se chegou a 0
            if san_depois == 0:
                embed_colapso = discord.Embed(
                    title="☠️ COLAPSO TOTAL",
                    description=(
                        f"**{ficha['nome']}** chegou a **0 Sanidade**.\n\n"
                        "O véu entre a mente e o Outro Lado se rasgou completamente. "
                        "O personagem está em risco de loucura permanente ou possessão.\n\n"
                        "*Use `/san recuperar` após descanso, terapia ou ritual de estabilização.*"
                    ),
                    color=0x000000
                )
                embed_colapso.set_footer(text=FOOTER_TEXT)
                await interaction.channel.send(embed=embed_colapso)
        else:
            # Sem limiar cruzado — resposta simples
            await interaction.response.send_message(embed=embed_dano)

    # ── /san recuperar ────────────────────────────────────────────────────────

    @san_group.command(
        name="recuperar",
        description="Recupera pontos de Sanidade (descanso, terapia, rituais)"
    )
    @app_commands.describe(
        valor="Quantidade de SAN a recuperar (1–20)",
        causa="Como a sanidade foi recuperada (ex: meditação, terapia, descanso)"
    )
    async def san_recuperar(
        self,
        interaction: discord.Interaction,
        valor: app_commands.Range[int, 1, 20],
        causa: str = "descanso e recuperação"
    ):
        """Recupera SAN com descrição do novo estado"""
        ficha = await database.obter_personagem(str(interaction.user.id))
        if not ficha:
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="❌ Sem Ficha",
                    description="Use `/ficha` primeiro.",
                    color=0x8B0000
                ),
                ephemeral=True
            )
            return

        san_antes = ficha["san_atual"]
        san_max = ficha["san_max"]
        san_depois = min(san_max, san_antes + valor)
        real_recuperado = san_depois - san_antes

        estado_antes = _calcular_estado(san_antes, san_max)
        estado_depois = _calcular_estado(san_depois, san_max)
        info = ESTADOS_SAN[estado_depois]
        pct = (san_depois / san_max * 100) if san_max else 0

        await database.atualizar_status_personagem(
            str(interaction.user.id),
            ficha["pv_atual"],
            ficha["pe_atual"],
            san_depois
        )

        embed = discord.Embed(
            title=f"🧠 Sanidade recuperada — +{real_recuperado} SAN",
            color=info["cor"]
        )
        embed.add_field(
            name="Estado",
            value=(
                f"{info['icone']} **{estado_depois}** ({pct:.0f}%)\n"
                f"`{_barra_san(san_depois, san_max)}`\n"
                f"**{san_depois}/{san_max} SAN**"
            ),
            inline=False
        )

        if estado_antes != estado_depois:
            embed.add_field(
                name="✨ Melhora",
                value=f"~~{estado_antes}~~ → **{estado_depois}**",
                inline=False
            )

        embed.add_field(name="Como", value=f"*{causa}*", inline=False)

        if san_depois == san_max:
            embed.add_field(
                name="💚 Sanidade Plena",
                value="Você está completamente estável.",
                inline=False
            )

        embed.set_footer(text=FOOTER_TEXT)
        await interaction.response.send_message(embed=embed)

    # ── /san crise ────────────────────────────────────────────────────────────

    @san_group.command(
        name="crise",
        description="Desencadeia manualmente um evento de crise de sanidade narrado pelo Mestre"
    )
    @app_commands.describe(
        gatilho="O que desencadeou a crise (ex: 'ver o símbolo proibido', 'ouvir a voz da entidade')"
    )
    async def san_crise(
        self,
        interaction: discord.Interaction,
        gatilho: str = "o peso acumulado do horror"
    ):
        """Força uma narração de crise de sanidade sem alterar o valor de SAN"""
        ficha = await database.obter_personagem(str(interaction.user.id))
        if not ficha:
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="❌ Sem Ficha",
                    description="Use `/ficha` primeiro.",
                    color=0x8B0000
                ),
                ephemeral=True
            )
            return

        san_a = ficha["san_atual"]
        san_m = ficha["san_max"]
        estado = _calcular_estado(san_a, san_m)

        # Usa o estado atual ou pelo menos "Abalado" para ter eventos
        estado_evento = estado if estado != "Estável" else "Abalado"
        info = ESTADOS_SAN[estado_evento]

        await interaction.response.defer()

        aventura = await database.obter_aventura_ativa(str(interaction.user.id))
        historico_resumo = ""
        if aventura and aventura.get("historico"):
            ultimas = aventura["historico"][-6:]
            historico_resumo = "\n".join(
                f"[{m['role'].upper()}]: {m['content'][:300]}"
                for m in ultimas
            )

        narrativa = await _narrar_choque(ficha, estado_evento, gatilho, historico_resumo)

        embed = discord.Embed(
            title=f"{info['icone']} Crise de Sanidade",
            description=narrativa[:4096],
            color=info["cor"]
        )
        embed.set_author(
            name=f"{ficha['nome']} • {estado_evento} • {san_a}/{san_m} SAN",
            icon_url=interaction.user.display_avatar.url
        )
        embed.set_footer(
            text=f"{FOOTER_TEXT} | Gatilho: {gatilho[:60]}"
        )
        await interaction.followup.send(embed=embed)

        if aventura:
            await database.adicionar_mensagem_historico(
                aventura["id"], "user",
                f"[{ficha['nome']} teve uma crise de sanidade — {gatilho}]"
            )
            await database.adicionar_mensagem_historico(
                aventura["id"], "assistant", narrativa
            )


async def setup(bot):
    await bot.add_cog(SanidadeCog(bot))
