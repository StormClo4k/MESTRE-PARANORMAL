"""
Cog de aventura — sistema de jogo principal com narração via Gemini
Gerencia o fluxo de aventuras: nova, continuar, encerrar e mensagens de jogo
"""
import discord
from discord import app_commands
from discord.ext import commands
from google import genai
from google.genai import types
import re
import database
from config import COR_EMBED, FOOTER_TEXT, GEMINI_API_KEY, GEMINI_MODEL
from prompts.mestre import montar_prompt, montar_prompt_grupo

# Configura o cliente Gemini (nova SDK google-genai)
_gemini_client = genai.Client(api_key=GEMINI_API_KEY)

# Regex para status solo: [STATUS:PV=-3 SAN=-5]
STATUS_REGEX = re.compile(r'\[STATUS:([^\]]+)\]', re.IGNORECASE)
# Regex para status de grupo: [STATUS:Nome PV=-3 SAN=-5]
GROUP_STATUS_REGEX = re.compile(r'\[STATUS:([^\s\]]+)\s+([^\]]*)\]', re.IGNORECASE)
MUDANCA_REGEX = re.compile(r'(PV|PE|SAN)=([+-]?\d+)', re.IGNORECASE)
# Marcadores especiais do Mestre
SUBIR_NEX_REGEX = re.compile(r'\[SUBIR_NEX\]', re.IGNORECASE)
INTERLUDIO_REGEX = re.compile(r'\[INTERLUDIO\]', re.IGNORECASE)

MAX_MEMBROS_GRUPO = 4


def _embed_mestre(titulo: str, descricao: str) -> discord.Embed:
    """Cria embed no estilo do Mestre Paranormal"""
    embed = discord.Embed(title=titulo, description=descricao, color=COR_EMBED)
    embed.set_footer(text=FOOTER_TEXT)
    return embed


def embed_acoes_rapidas(eh_grupo: bool = False) -> discord.Embed:
    """Painel compacto com os comandos disponíveis após cada narração do Mestre"""
    embed = discord.Embed(title="📋 O que fazer agora?", color=0x1a1a2e)
    embed.add_field(
        name="⚔️ Continuar a História",
        value="`/jogar <ação>` — Descreva o que seu personagem faz",
        inline=False
    )
    embed.add_field(
        name="🎲 Testes & Dados",
        value="`/rolar <atributo>` — Role um teste (ex: Investigação)\n"
              "`/dado <fórmula>` — Dado livre (ex: `2d6+3`)",
        inline=True
    )
    embed.add_field(
        name="📊 Personagem",
        value="`/status` — Ver PV, PE e Sanidade\n"
              "`/inventario` — Ver seus itens",
        inline=True
    )
    embed.add_field(
        name="⚙️ Aventura",
        value="`/combate` — Painel de combate\n"
              "`/resumo` — Relatório de campo",
        inline=True
    )
    if eh_grupo:
        embed.add_field(
            name="👥 Grupo",
            value="`/convidar @jogador` — Convidar alguém\n"
                  "`/sair_aventura` — Sair do grupo",
            inline=True
        )
    embed.set_footer(text="Use /aventura para pausar ou encerrar")
    return embed


async def chamar_gemini(system_prompt: str, mensagem_usuario: str) -> str:
    """
    Envia mensagem para o Gemini com o contexto completo.
    Retorna a resposta do modelo ou uma mensagem de erro amigável.
    """
    try:
        resposta = _gemini_client.models.generate_content(
            model=GEMINI_MODEL,
            contents=mensagem_usuario,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.9,
                max_output_tokens=2048,
            )
        )
        return resposta.text.replace("\\n", "\n")

    except Exception as e:
        erro = str(e)
        if "quota" in erro.lower() or "429" in erro or "RESOURCE_EXHAUSTED" in erro:
            return (
                "*O Mestre consulta seus pergaminhos... mas as visões estão turvas por ora.*\n\n"
                "*(Limite de requisições da API atingido. Tente novamente em alguns instantes.)*"
            )
        elif "safety" in erro.lower() or "SAFETY" in erro:
            return (
                "*O Mestre hesita, como se forças invisíveis impedissem a narração...*\n\n"
                "*(Conteúdo bloqueado pelos filtros de segurança. Tente reformular sua ação.)*"
            )
        else:
            return (
                f"*Uma interferência paranormal interrompeu a comunicação com o Mestre...*\n\n"
                f"*(Erro: {erro[:200]})*"
            )


def limpar_marcadores(texto: str) -> str:
    """Remove todos os marcadores especiais do texto antes de exibir"""
    texto = SUBIR_NEX_REGEX.sub("", texto)
    texto = INTERLUDIO_REGEX.sub("", texto)
    return texto.strip()


def extrair_e_limpar_status(texto: str) -> tuple[str, dict]:
    """
    Extrai atualizações de status do texto e retorna o texto limpo + mudanças.
    Formato esperado: [STATUS:PV=-3 PE=-1 SAN=-5]
    """
    mudancas = {}
    texto_limpo = texto

    for match in STATUS_REGEX.finditer(texto):
        conteudo = match.group(1)
        for stat_match in MUDANCA_REGEX.finditer(conteudo):
            stat = stat_match.group(1).upper()
            valor = int(stat_match.group(2))
            mudancas[stat] = mudancas.get(stat, 0) + valor
        texto_limpo = texto_limpo.replace(match.group(0), "").strip()

    return texto_limpo, mudancas


def extrair_status_grupo(texto: str) -> tuple[str, dict[str, dict]]:
    """
    Extrai STATUS nomeados para grupos: [STATUS:Nome PV=-3 SAN=-5]
    Retorna (texto_limpo, {nome_lower: {stat: val}})
    """
    mudancas: dict[str, dict] = {}
    texto_limpo = texto
    for match in GROUP_STATUS_REGEX.finditer(texto):
        nome = match.group(1).strip()
        conteudo = match.group(2)
        stats = {}
        for sm in MUDANCA_REGEX.finditer(conteudo):
            s = sm.group(1).upper()
            v = int(sm.group(2))
            stats[s] = stats.get(s, 0) + v
        if stats:
            chave = nome.lower()
            for s, v in stats.items():
                mudancas.setdefault(chave, {})[s] = mudancas.get(chave, {}).get(s, 0) + v
        texto_limpo = texto_limpo.replace(match.group(0), "").strip()
    return texto_limpo, mudancas


async def aplicar_mudancas_status(user_id: str, ficha: dict, mudancas: dict) -> str:
    """Aplica as mudanças de status no banco de dados e retorna texto de resumo"""
    if not mudancas:
        return ""

    pv = ficha["pv_atual"]
    pe = ficha["pe_atual"]
    san = ficha["san_atual"]
    avisos = []

    if "PV" in mudancas:
        pv = max(0, min(ficha["pv_max"], pv + mudancas["PV"]))
        if mudancas["PV"] < 0:
            avisos.append(f"❤️ PV: {ficha['pv_atual']} → **{pv}**")
        else:
            avisos.append(f"❤️ PV recuperado: {ficha['pv_atual']} → **{pv}**")

    if "PE" in mudancas:
        pe = max(0, min(ficha["pe_max"], pe + mudancas["PE"]))
        if mudancas["PE"] < 0:
            avisos.append(f"🔵 PE: {ficha['pe_atual']} → **{pe}**")
        else:
            avisos.append(f"🔵 PE recuperado: {ficha['pe_atual']} → **{pe}**")

    if "SAN" in mudancas:
        san = max(0, min(ficha["san_max"], san + mudancas["SAN"]))
        if mudancas["SAN"] < 0:
            avisos.append(f"🧠 SAN: {ficha['san_atual']} → **{san}**")
        else:
            avisos.append(f"🧠 SAN recuperada: {ficha['san_atual']} → **{san}**")

    await database.atualizar_status_personagem(user_id, pv, pe, san)

    # Avisos de estado crítico
    if pv == 0:
        avisos.append("💀 **INCONSCIENTE!** PV chegou a 0 — o agente está fora de combate.")
    elif pv <= ficha["pv_max"] // 4:
        avisos.append("⚠️ **Estado crítico!** PV muito baixo — busque cobertura ou cura imediata.")

    if san <= 0:
        avisos.append("🌀 **COLAPSO MENTAL!** Sanidade perdida completamente — o agente entrou em colapso.")
    elif san <= ficha["san_max"] // 4:
        avisos.append("😰 **Sanidade crítica!** O agente está à beira do enlouquecimento.")
    elif san <= ficha["san_max"] // 2:
        avisos.append("😟 *Perturbado* — a mente do agente começa a ser afetada pelo Outro Lado.")

    return "\n".join(avisos)


# ─── VIEW: SUBIR NEX ─────────────────────────────────────────────────────────

class SubirNexView(discord.ui.View):
    """Botão de progressão de NEX sugerido pelo Mestre"""

    def __init__(self, user_id: str):
        super().__init__(timeout=300)
        self.user_id = user_id
        self.usado = False

    @discord.ui.button(label="⬆️ Subir NEX", style=discord.ButtonStyle.success, emoji="⭐")
    async def subir_nex(self, interaction: discord.Interaction, button: discord.ui.Button):
        if str(interaction.user.id) != self.user_id:
            await interaction.response.send_message("Este botão não é seu.", ephemeral=True)
            return
        if self.usado:
            return
        self.usado = True
        self.stop()

        from cogs.progressao import _proximo_nex, _titulo_nex, _barra_nex, GANHOS_POR_CLASSE, HABILIDADES_MARCO

        ficha = await database.obter_personagem(self.user_id)
        if not ficha:
            await interaction.response.send_message("Ficha não encontrada.", ephemeral=True)
            return

        nex_atual = ficha["nex"]
        nex_novo = _proximo_nex(nex_atual)
        if not nex_novo:
            await interaction.response.send_message("Você já está no NEX máximo!", ephemeral=True)
            return

        classe = ficha["classe"]
        pv_g, pe_g, san_g = GANHOS_POR_CLASSE[classe]
        marco = HABILIDADES_MARCO.get(nex_novo, {})
        hab_info = marco.get(classe)

        ganhos = {
            "nex_novo": nex_novo,
            "pv_ganho": pv_g,
            "pe_ganho": pe_g,
            "san_ganho": san_g,
            "habilidade_nova": hab_info[0] if hab_info else None,
        }

        ok = await database.subir_nex_personagem(self.user_id, ganhos)
        if not ok:
            await interaction.response.send_message("Erro ao aplicar progressão.", ephemeral=True)
            return

        for item in self.children:
            item.disabled = True
        await interaction.message.edit(view=self)

        embed = discord.Embed(
            title=f"🎉 NEX {nex_novo}% Alcançado!",
            description=(
                f"**{ficha['nome']}** avançou para **NEX {nex_novo}%** — "
                f"*{_titulo_nex(nex_novo)}*.\n\n"
                f"`{_barra_nex(nex_novo)}`"
            ),
            color=0x27AE60
        )
        embed.add_field(
            name="📊 Novos Máximos",
            value=(
                f"❤️ PV: **{ficha['pv_max'] + pv_g}** (+{pv_g})\n"
                f"🔵 PE: **{ficha['pe_max'] + pe_g}** (+{pe_g})\n"
                f"🧠 SAN: **{ficha['san_max'] + san_g}** (+{san_g})"
            ),
            inline=True
        )
        if hab_info:
            embed.add_field(
                name="✨ Habilidade Desbloqueada!",
                value=f"**{hab_info[0]}**\n{hab_info[1]}",
                inline=False
            )
        proximo = _proximo_nex(nex_novo)
        if proximo:
            embed.add_field(
                name="🔮 Próximo Passo",
                value=f"Continue sua jornada rumo ao **NEX {proximo}%**",
                inline=False
            )
        embed.set_footer(text=FOOTER_TEXT)
        await interaction.response.send_message(embed=embed)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


# ─── VIEW: INTERLÚDIO ────────────────────────────────────────────────────────

class InterludioView(discord.ui.View):
    """Botão de interlúdio — descanso e recuperação entre cenas"""

    def __init__(self, user_id: str, aventura_id: int):
        super().__init__(timeout=300)
        self.user_id = user_id
        self.aventura_id = aventura_id
        self.usado = False

    @discord.ui.button(label="🏨 Descansar (Interlúdio)", style=discord.ButtonStyle.primary, emoji="💤")
    async def descansar(self, interaction: discord.Interaction, button: discord.ui.Button):
        if str(interaction.user.id) != self.user_id:
            await interaction.response.send_message("Este botão não é seu.", ephemeral=True)
            return
        if self.usado:
            return
        self.usado = True
        self.stop()

        ficha = await database.obter_personagem(self.user_id)
        if not ficha:
            await interaction.response.send_message("Ficha não encontrada.", ephemeral=True)
            return

        # Restaura PV, PE e SAN ao máximo
        pv_antes = ficha["pv_atual"]
        pe_antes = ficha["pe_atual"]
        san_antes = ficha["san_atual"]

        await database.atualizar_status_personagem(
            self.user_id,
            ficha["pv_max"],
            ficha["pe_max"],
            ficha["san_max"]
        )

        # Registra o interlúdio no histórico
        await database.adicionar_mensagem_historico(
            self.aventura_id, "user",
            "[O agente descansou durante um interlúdio — PV, PE e SAN restaurados ao máximo.]"
        )

        for item in self.children:
            item.disabled = True
        await interaction.message.edit(view=self)

        embed = discord.Embed(
            title="💤 Interlúdio — Descanso Completo",
            description=(
                f"**{ficha['nome']}** aproveitou o momento de calmaria para descansar.\n\n"
                f"*O agente recuperou suas forças antes de continuar a missão.*"
            ),
            color=0x2ECC71
        )
        embed.add_field(
            name="❤️ PV",
            value=f"{pv_antes} → **{ficha['pv_max']}** (máximo)",
            inline=True
        )
        embed.add_field(
            name="🔵 PE",
            value=f"{pe_antes} → **{ficha['pe_max']}** (máximo)",
            inline=True
        )
        embed.add_field(
            name="🧠 SAN",
            value=f"{san_antes} → **{ficha['san_max']}** (máximo)",
            inline=True
        )
        embed.add_field(
            name="📌 Próximo Passo",
            value="Use `/jogar` para continuar a aventura quando estiver pronto.",
            inline=False
        )
        embed.set_footer(text=FOOTER_TEXT)
        await interaction.response.send_message(embed=embed)

    @discord.ui.button(label="▶️ Continuar sem descansar", style=discord.ButtonStyle.secondary)
    async def continuar(self, interaction: discord.Interaction, button: discord.ui.Button):
        if str(interaction.user.id) != self.user_id:
            await interaction.response.send_message("Este botão não é seu.", ephemeral=True)
            return
        if self.usado:
            return
        self.usado = True
        self.stop()

        for item in self.children:
            item.disabled = True
        await interaction.message.edit(view=self)
        await interaction.response.send_message(
            embed=_embed_mestre(
                "▶️ Continuando a Missão",
                "*O agente ignora o cansaço e segue em frente. A missão não pode esperar.*"
            ),
            ephemeral=True
        )

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


# ─── VIEW: CONVITE DE GRUPO ───────────────────────────────────────────────────

class ConviteView(discord.ui.View):
    """Botões de aceitar/recusar convite para aventura em grupo"""

    def __init__(self, lider: discord.Member, convidado: discord.Member, aventura_id: int, aventura_titulo: str):
        super().__init__(timeout=120)
        self.lider = lider
        self.convidado = convidado
        self.aventura_id = aventura_id
        self.aventura_titulo = aventura_titulo
        self.respondido = False

    @discord.ui.button(label="✅ Aceitar Convite", style=discord.ButtonStyle.success)
    async def aceitar(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.convidado.id:
            await interaction.response.send_message("Apenas o convidado pode aceitar este convite.", ephemeral=True)
            return
        if self.respondido:
            return
        self.respondido = True
        self.stop()

        aventura_existente = await database.obter_aventura_ativa(str(self.convidado.id))
        if not aventura_existente:
            aventura_existente = await database.obter_aventura_como_membro(str(self.convidado.id))
        if aventura_existente:
            for item in self.children:
                item.disabled = True
            await interaction.message.edit(view=self)
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="❌ Convite Recusado Automaticamente",
                    description=f"{self.convidado.mention} já está em outra aventura ativa.",
                    color=0x8B0000
                ).set_footer(text=FOOTER_TEXT),
            )
            return

        total = await database.contar_membros_aventura(self.aventura_id)
        if total >= MAX_MEMBROS_GRUPO:
            for item in self.children:
                item.disabled = True
            await interaction.message.edit(view=self)
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="❌ Grupo Cheio",
                    description=f"A aventura já está com {MAX_MEMBROS_GRUPO} agentes — capacidade máxima.",
                    color=0x8B0000
                ).set_footer(text=FOOTER_TEXT)
            )
            return

        adicionado = await database.adicionar_membro_aventura(self.aventura_id, str(self.convidado.id))

        for item in self.children:
            item.disabled = True
        await interaction.message.edit(view=self)

        if adicionado:
            embed = discord.Embed(
                title="🤝 Grupo Formado!",
                description=(
                    f"{self.convidado.mention} entrou para a aventura **{self.aventura_titulo}**!\n\n"
                    f"Use `/jogar` para participar da narração. "
                    f"O Mestre levará seu personagem em conta a partir de agora."
                ),
                color=0x27AE60
            )
            embed.set_footer(text=FOOTER_TEXT)
            await interaction.response.send_message(embed=embed)
        else:
            await interaction.response.send_message("❌ Não foi possível adicionar ao grupo. Tente novamente.", ephemeral=True)

    @discord.ui.button(label="❌ Recusar", style=discord.ButtonStyle.secondary)
    async def recusar(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.convidado.id:
            await interaction.response.send_message("Apenas o convidado pode recusar este convite.", ephemeral=True)
            return
        if self.respondido:
            return
        self.respondido = True
        self.stop()

        for item in self.children:
            item.disabled = True
        await interaction.message.edit(view=self)
        await interaction.response.send_message(
            embed=discord.Embed(
                title="❌ Convite Recusado",
                description=f"{self.convidado.mention} recusou o convite para a aventura.",
                color=0x888888
            ).set_footer(text=FOOTER_TEXT)
        )

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


# ─── VIEW: MENU PRINCIPAL ─────────────────────────────────────────────────────

class MenuAventuraView(discord.ui.View):
    """Menu principal com botões de Nova, Continuar e Encerrar aventura"""

    def __init__(self, cog, user_id: str, tem_aventura_ativa: bool):
        super().__init__(timeout=180)
        self.cog = cog
        self.user_id = user_id
        self.tem_aventura_ativa = tem_aventura_ativa

    @discord.ui.button(label="🗺️ Nova Aventura", style=discord.ButtonStyle.danger)
    async def nova_aventura(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != int(self.user_id):
            await interaction.response.send_message("Este menu não é seu.", ephemeral=True)
            return
        await interaction.response.defer()
        await self.cog.iniciar_nova_aventura(interaction)
        self.stop()

    @discord.ui.button(label="▶️ Continuar Aventura", style=discord.ButtonStyle.primary)
    async def continuar_aventura(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != int(self.user_id):
            await interaction.response.send_message("Este menu não é seu.", ephemeral=True)
            return
        await interaction.response.defer()
        await self.cog.continuar_aventura(interaction)
        self.stop()

    @discord.ui.button(label="🔚 Encerrar Aventura", style=discord.ButtonStyle.secondary)
    async def encerrar_aventura(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != int(self.user_id):
            await interaction.response.send_message("Este menu não é seu.", ephemeral=True)
            return
        await interaction.response.defer()
        await self.cog.encerrar_aventura_atual(interaction)
        self.stop()


class ConfirmacaoAbandonarView(discord.ui.View):
    """Confirmação para abandonar aventura ativa"""

    def __init__(self):
        super().__init__(timeout=60)
        self.resposta = None

    @discord.ui.button(label="⚔️ Sim, abandonar", style=discord.ButtonStyle.danger)
    async def sim(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.resposta = True
        await interaction.response.defer()
        self.stop()

    @discord.ui.button(label="↩️ Não, voltar", style=discord.ButtonStyle.secondary)
    async def nao(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.resposta = False
        await interaction.response.defer()
        self.stop()


# ─── COG PRINCIPAL ────────────────────────────────────────────────────────────

class AventuraCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.usuarios_em_aventura: dict[str, int] = {}

    @app_commands.command(name="aventura", description="Menu de aventuras do Mestre Paranormal")
    async def aventura(self, interaction: discord.Interaction):
        """Exibe o menu principal de aventuras"""
        ficha = await database.obter_personagem(str(interaction.user.id))
        if not ficha:
            await interaction.response.send_message(
                embed=_embed_mestre(
                    "❌ Sem Ficha de Personagem",
                    "Você precisa criar uma ficha antes de aventurar-se.\nUse `/ficha` para criar seu personagem!"
                ),
                ephemeral=True
            )
            return

        aventura_ativa = await database.obter_aventura_ativa(str(interaction.user.id))
        aventura_como_membro = None
        if not aventura_ativa:
            aventura_como_membro = await database.obter_aventura_como_membro(str(interaction.user.id))

        aventura_exibida = aventura_ativa or aventura_como_membro

        info_grupo = ""
        if aventura_exibida:
            membros = await database.obter_membros_aventura(aventura_exibida["id"])
            if len(membros) > 1:
                ids_membros = [m["discord_user_id"] for m in membros if m["discord_user_id"] != str(interaction.user.id)]
                mencoes = []
                for uid in ids_membros:
                    membro_disc = interaction.guild.get_member(int(uid)) if interaction.guild else None
                    mencoes.append(membro_disc.display_name if membro_disc else f"ID:{uid[:6]}")
                info_grupo = f"\n👥 Grupo: {', '.join(mencoes)}"
            if aventura_como_membro:
                lider = interaction.guild.get_member(int(aventura_exibida["discord_user_id"])) if interaction.guild else None
                info_grupo += f"\n*(você foi convidado por {lider.display_name if lider else 'outro jogador'})*"

        # Monta info de status do personagem
        pv_pct = f"{ficha['pv_atual']}/{ficha['pv_max']}"
        pe_pct = f"{ficha['pe_atual']}/{ficha['pe_max']}"
        san_pct = f"{ficha['san_atual']}/{ficha['san_max']}"

        embed = _embed_mestre(
            "🌑 Mestre Paranormal — Menu de Aventuras",
            f"**{ficha['nome']}** — {ficha['classe']} | NEX {ficha['nex']}%\n"
            f"❤️ {pv_pct} PV | 🔵 {pe_pct} PE | 🧠 {san_pct} SAN\n\n"
            + (
                f"📖 Aventura em andamento: **{aventura_exibida['titulo']}**\n"
                f"Status: {aventura_exibida['status'].capitalize()}{info_grupo}\n\n"
                if aventura_exibida else
                "*Nenhuma aventura ativa no momento.*\n\n"
            )
            + "O que deseja fazer?"
        )

        view = MenuAventuraView(self, str(interaction.user.id), aventura_ativa is not None)
        await interaction.response.send_message(embed=embed, view=view)

    async def iniciar_nova_aventura(self, interaction: discord.Interaction):
        """Inicia uma nova aventura, solicitando confirmação se houver uma ativa"""
        user_id = str(interaction.user.id)
        canal = interaction.channel

        aventura_ativa = await database.obter_aventura_ativa(user_id)
        if aventura_ativa:
            embed = _embed_mestre(
                "⚠️ Aventura em Andamento",
                f"Você tem uma aventura ativa: **{aventura_ativa['titulo']}**\n\n"
                "Abandonar esta aventura encerrará o progresso atual. Deseja continuar?"
            )
            view = ConfirmacaoAbandonarView()
            await canal.send(embed=embed, view=view)
            await view.wait()

            if not view.resposta:
                await canal.send(embed=_embed_mestre(
                    "↩️ Operação Cancelada",
                    "Sua aventura atual continua. Continue narrando suas ações!"
                ))
                return

            await database.encerrar_aventura(aventura_ativa["id"])
            if user_id in self.usuarios_em_aventura:
                del self.usuarios_em_aventura[user_id]

        ficha = await database.obter_personagem(user_id)

        await canal.send(embed=_embed_mestre(
            "⏳ Preparando a Aventura...",
            "*O Mestre consulta seus grimórios e prepara o cenário...*"
        ))

        titulo_prompt = (
            f"Gere APENAS um título curto e temático (máximo 6 palavras) para uma aventura de "
            f"Ordem Paranormal para um {ficha['classe']} com origem {ficha['origem']}. "
            "Seja criativo e assustador. Responda APENAS com o título, sem aspas ou explicações."
        )
        try:
            resp_titulo = _gemini_client.models.generate_content(
                model=GEMINI_MODEL,
                contents=titulo_prompt
            )
            titulo = resp_titulo.text.strip().strip('"').strip("'")[:80]
        except Exception:
            titulo = "O Véu se Rasga"

        aventura_id = await database.criar_aventura(user_id, titulo)
        self.usuarios_em_aventura[user_id] = aventura_id

        system_prompt = montar_prompt(ficha, [])
        abertura = await chamar_gemini(
            system_prompt,
            f"Inicie uma nova aventura de Ordem Paranormal para o personagem {ficha['nome']}, "
            f"um {ficha['origem']} que se tornou {ficha['classe']} com NEX {ficha['nex']}%. "
            "Crie um cenário imersivo no Brasil contemporâneo com um mistério paranormal urgente. "
            "Narre em segunda pessoa (você) com descrições sensoriais ricas e termine com "
            "uma situação que exija uma decisão imediata do agente."
        )

        abertura_limpa = limpar_marcadores(abertura)
        await database.adicionar_mensagem_historico(aventura_id, "assistant", abertura_limpa)

        embed_abertura = discord.Embed(
            title=f"📖 {titulo}",
            description=abertura_limpa[:4096],
            color=COR_EMBED
        )
        embed_abertura.set_author(name="⚫ Mestre Paranormal")
        embed_abertura.set_footer(text=f"{FOOTER_TEXT} | Aventura iniciada")
        await canal.send(embed=embed_abertura)
        await canal.send(embed=embed_acoes_rapidas())
        await database.reativar_aventura(aventura_id)

    async def continuar_aventura(self, interaction: discord.Interaction):
        """Retoma a aventura pausada do usuário"""
        user_id = str(interaction.user.id)
        canal = interaction.channel

        aventura = await database.obter_aventura_ativa(user_id)
        if not aventura:
            await canal.send(embed=_embed_mestre(
                "❌ Sem Aventura para Continuar",
                "Você não tem nenhuma aventura em andamento.\nUse **🗺️ Nova Aventura** para começar!"
            ))
            return

        self.usuarios_em_aventura[user_id] = aventura["id"]
        await database.reativar_aventura(aventura["id"])

        ficha = await database.obter_personagem(user_id)
        historico = aventura["historico"]

        system_prompt = montar_prompt(ficha, historico)
        retomada = await chamar_gemini(
            system_prompt,
            "O jogador retornou à aventura. Faça um breve resumo cinematográfico do que aconteceu "
            "(2-3 frases) e reapresente a situação atual de forma imersiva, como se fosse o "
            "'previously on' de uma série. Termine com a cena atual e o que o personagem precisa decidir."
        )

        retomada_limpa = limpar_marcadores(retomada)
        await database.adicionar_mensagem_historico(aventura["id"], "assistant", retomada_limpa)

        embed = discord.Embed(
            title=f"▶️ Retomando: {aventura['titulo']}",
            description=retomada_limpa[:4096],
            color=COR_EMBED
        )
        embed.set_author(name="⚫ Mestre Paranormal")
        embed.set_footer(text=f"{FOOTER_TEXT} | Continue digitando suas ações")
        await canal.send(embed=embed)
        await canal.send(embed=embed_acoes_rapidas())

    async def encerrar_aventura_atual(self, interaction: discord.Interaction):
        """Encerra a aventura ativa com um resumo épico e sugere progressão de NEX"""
        user_id = str(interaction.user.id)
        canal = interaction.channel

        aventura = await database.obter_aventura_ativa(user_id)
        if not aventura:
            await canal.send(embed=_embed_mestre(
                "❌ Sem Aventura Ativa",
                "Você não tem nenhuma aventura em andamento para encerrar."
            ))
            return

        await canal.send(embed=_embed_mestre(
            "⏳ Encerrando a Aventura...",
            "*O Mestre tece as últimas linhas desta história...*"
        ))

        ficha = await database.obter_personagem(user_id)
        historico = aventura["historico"]

        system_prompt = montar_prompt(ficha, historico)
        resumo = await chamar_gemini(
            system_prompt,
            "Esta aventura foi encerrada pelo agente. Crie um resumo épico e conclusivo:\n"
            "1. Narre as escolhas mais marcantes do personagem\n"
            "2. Destaque os perigos enfrentados e superados\n"
            "3. Descreva o desfecho final de forma dramática\n"
            "4. Escreva como uma crônica registrada nos arquivos do Ordo Realitas\n"
            "5. Se o agente realizou algo verdadeiramente significativo nesta missão, "
            "adicione [SUBIR_NEX] ao final.\n"
            "Honre o esforço do agente independente do resultado."
        )

        # Verifica se deve sugerir NEX antes de limpar marcadores
        sugere_nex = bool(SUBIR_NEX_REGEX.search(resumo))
        resumo_limpo = limpar_marcadores(resumo)

        await database.encerrar_aventura(aventura["id"])
        await database.remover_todos_membros_aventura(aventura["id"])
        if user_id in self.usuarios_em_aventura:
            del self.usuarios_em_aventura[user_id]

        embed = discord.Embed(
            title=f"🔚 Fim de: {aventura['titulo']}",
            description=resumo_limpo[:4096],
            color=COR_EMBED
        )
        embed.set_author(name="⚫ Mestre Paranormal")
        embed.set_footer(text=f"{FOOTER_TEXT} | Aventura concluída")
        await canal.send(embed=embed)

        # Sugere NEX se o Gemini indicou
        if sugere_nex:
            embed_nex = discord.Embed(
                title="⭐ O Ordo Reconhece Seu Crescimento",
                description=(
                    f"*O Conselho do Ordo Realitas avalia o relatório de {ficha['nome']}...*\n\n"
                    f"Suas ações nesta missão demonstram evolução clara no contato com o Outro Lado. "
                    f"O Ordo autoriza seu avanço de NEX."
                ),
                color=0x9B59B6
            )
            embed_nex.set_footer(text=FOOTER_TEXT)
            await canal.send(embed=embed_nex, view=SubirNexView(user_id=user_id))

        await canal.send(embed=_embed_mestre(
            "🌑 De Volta ao Início",
            "A aventura chegou ao fim. Use `/aventura` para começar uma nova missão!"
        ))

    @app_commands.command(name="jogar", description="Envie sua ação durante uma aventura ativa")
    @app_commands.describe(acao="O que você faz? Descreva a ação do seu personagem")
    async def jogar(self, interaction: discord.Interaction, acao: str):
        """Comando principal de jogo — suporta solo e grupo."""
        user_id = str(interaction.user.id)

        ficha = await database.obter_personagem(user_id)
        if not ficha:
            await interaction.response.send_message(
                embed=_embed_mestre(
                    "❌ Sem Personagem",
                    "Você precisa criar uma ficha antes de jogar.\nUse `/ficha` para criar seu personagem!"
                ),
                ephemeral=True
            )
            return

        aventura = await database.obter_aventura_ativa(user_id)
        if not aventura:
            aventura = await database.obter_aventura_como_membro(user_id)

        if not aventura or aventura["status"] != "ativa":
            await interaction.response.send_message(
                embed=_embed_mestre(
                    "❌ Sem Aventura Ativa",
                    "Você não está em uma aventura no momento.\nUse `/aventura` para iniciar ou continuar uma!"
                ),
                ephemeral=True
            )
            return

        aventura_id = aventura["id"]
        self.usuarios_em_aventura[user_id] = aventura_id

        await interaction.response.defer()

        membros = await database.obter_membros_aventura(aventura_id)
        eh_grupo = len(membros) > 1

        acao_historico = f"[{ficha['nome']}]: {acao}" if eh_grupo else acao
        await database.adicionar_mensagem_historico(aventura_id, "user", acao_historico)

        aventura_atual = await database.obter_aventura_ativa(aventura["discord_user_id"])
        if not aventura_atual:
            aventura_atual = await database.obter_aventura_como_membro(user_id)
        historico = aventura_atual["historico"] if aventura_atual else []

        if eh_grupo:
            fichas_grupo = []
            for m in membros:
                f = await database.obter_personagem(m["discord_user_id"])
                if f:
                    fichas_grupo.append(f)
            if not fichas_grupo:
                fichas_grupo = [ficha]
            system_prompt = montar_prompt_grupo(fichas_grupo, historico, ficha["nome"])
        else:
            system_prompt = montar_prompt(ficha, historico)

        resposta_bruta = await chamar_gemini(system_prompt, acao_historico if eh_grupo else acao)

        # Detecta marcadores antes de limpar
        sugere_nex = bool(SUBIR_NEX_REGEX.search(resposta_bruta))
        sugere_interludio = bool(INTERLUDIO_REGEX.search(resposta_bruta))

        # Extrai e aplica mudanças de status
        if eh_grupo:
            resposta_sem_status, mudancas_grupo = extrair_status_grupo(resposta_bruta)
        else:
            resposta_sem_status, mudancas_solo = extrair_e_limpar_status(resposta_bruta)
            mudancas_grupo = {ficha["nome"].lower(): mudancas_solo} if mudancas_solo else {}

        # Remove marcadores especiais do texto final
        resposta_limpa = limpar_marcadores(resposta_sem_status)

        await database.adicionar_mensagem_historico(aventura_id, "assistant", resposta_limpa)

        # Aplica mudanças de status
        partes_status = []
        if mudancas_grupo and eh_grupo:
            nome_para_membro = {}
            for m in membros:
                f_m = await database.obter_personagem(m["discord_user_id"])
                if f_m:
                    nome_para_membro[f_m["nome"].lower()] = (m["discord_user_id"], f_m)
            for nome_chave, mudancas in mudancas_grupo.items():
                if nome_chave in nome_para_membro and mudancas:
                    uid, f_alvo = nome_para_membro[nome_chave]
                    txt = await aplicar_mudancas_status(uid, f_alvo, mudancas)
                    if txt:
                        partes_status.append(f"**{f_alvo['nome']}:** {txt}")
        elif mudancas_grupo and not eh_grupo:
            mudancas_solo = mudancas_grupo.get(ficha["nome"].lower(), {})
            if mudancas_solo:
                txt = await aplicar_mudancas_status(user_id, ficha, mudancas_solo)
                if txt:
                    partes_status.append(txt)

        # Mostra a ação do jogador
        embed_acao = discord.Embed(
            description=f"**{ficha['nome']} →** {acao}",
            color=0x5865F2
        )
        await interaction.followup.send(embed=embed_acao)

        # Envia a narração do Mestre em chunks
        chunks = [resposta_limpa[i:i+4096] for i in range(0, len(resposta_limpa), 4096)]
        for idx, chunk in enumerate(chunks):
            embed = discord.Embed(description=chunk, color=COR_EMBED)
            if idx == 0:
                embed.set_author(name="⚫ Mestre Paranormal")
            if idx == len(chunks) - 1:
                embed.set_footer(text=FOOTER_TEXT)
            await interaction.channel.send(embed=embed)

        # Atualização de status
        if partes_status:
            linhas_atuais = []
            for m in membros:
                f_atual = await database.obter_personagem(m["discord_user_id"])
                if f_atual:
                    linhas_atuais.append(
                        f"**{f_atual['nome']}** — "
                        f"❤️{f_atual['pv_atual']}/{f_atual['pv_max']} "
                        f"🔵{f_atual['pe_atual']}/{f_atual['pe_max']} "
                        f"🧠{f_atual['san_atual']}/{f_atual['san_max']}"
                    )
            status_embed = discord.Embed(
                title="📊 Atualização de Status",
                description="\n".join(partes_status),
                color=0x2b2d31
            )
            if linhas_atuais:
                status_embed.add_field(
                    name="Status Atual do Grupo" if eh_grupo else "Status Atual",
                    value="\n".join(linhas_atuais),
                    inline=False
                )
            status_embed.set_footer(text=FOOTER_TEXT)
            await interaction.channel.send(embed=status_embed)

        await interaction.channel.send(embed=embed_acoes_rapidas(eh_grupo=eh_grupo))

        # Sugere subir NEX
        if sugere_nex:
            embed_nex = discord.Embed(
                title="⭐ O Ordo Reconhece Seu Crescimento",
                description=(
                    f"*O Mestre Paranormal avalia a performance do agente...*\n\n"
                    f"**{ficha['nome']}**, suas ações demonstram evolução significativa no contato "
                    f"com o Outro Lado. O Ordo Realitas autoriza seu avanço de NEX."
                ),
                color=0x9B59B6
            )
            embed_nex.set_footer(text=FOOTER_TEXT)
            await interaction.channel.send(embed=embed_nex, view=SubirNexView(user_id=user_id))

        # Sugere interlúdio
        if sugere_interludio:
            embed_int = discord.Embed(
                title="💤 Momento de Descanso",
                description=(
                    "*O Mestre identifica uma janela de oportunidade...*\n\n"
                    f"**{ficha['nome']}**, há uma pausa na ação. "
                    f"Este é um bom momento para um **interlúdio** — descansar e recuperar forças "
                    f"antes de continuar a missão."
                ),
                color=0x2ECC71
            )
            embed_int.add_field(
                name="📊 Status Atual",
                value=(
                    f"❤️ PV: {ficha['pv_atual']}/{ficha['pv_max']} | "
                    f"🔵 PE: {ficha['pe_atual']}/{ficha['pe_max']} | "
                    f"🧠 SAN: {ficha['san_atual']}/{ficha['san_max']}"
                ),
                inline=False
            )
            embed_int.set_footer(text=FOOTER_TEXT)
            await interaction.channel.send(embed=embed_int, view=InterludioView(user_id=user_id, aventura_id=aventura_id))

    @app_commands.command(
        name="resumo",
        description="Gera um relatório de campo do Ordo Realitas com o histórico da aventura atual"
    )
    async def resumo(self, interaction: discord.Interaction):
        user_id = str(interaction.user.id)

        ficha = await database.obter_personagem(user_id)
        if not ficha:
            await interaction.response.send_message(
                embed=_embed_mestre("❌ Sem Ficha", "Use `/ficha` para criar seu personagem primeiro."),
                ephemeral=True
            )
            return

        aventura = await database.obter_aventura_ativa(user_id)
        if not aventura:
            await interaction.response.send_message(
                embed=_embed_mestre(
                    "❌ Sem Aventura Ativa",
                    "Não há aventura em andamento para resumir.\nUse `/aventura` para iniciar uma!"
                ),
                ephemeral=True
            )
            return

        historico = aventura.get("historico", [])
        if len(historico) < 2:
            await interaction.response.send_message(
                embed=_embed_mestre(
                    "📋 Aventura Muito Curta",
                    "A aventura ainda não tem conteúdo suficiente para gerar um relatório.\n"
                    "Continue jogando com `/jogar` e volte aqui mais tarde!"
                ),
                ephemeral=True
            )
            return

        await interaction.response.defer()

        inimigos_ativos = await database.listar_inimigos_ativos(aventura["id"])
        todos_inimigos = await database.listar_todos_inimigos(aventura["id"])

        lista_inimigos = ""
        if todos_inimigos:
            linhas = []
            for i in todos_inimigos:
                estado = "✅ Derrotado" if i["derrotado"] else f"⚔️ Ativo ({i['pv_atual']}/{i['pv_max']} PV)"
                linhas.append(f"- {i['nome']}: {estado}")
            lista_inimigos = "\n".join(linhas)
        else:
            lista_inimigos = "Nenhum inimigo registrado até o momento."

        historico_compilado = "\n\n".join(
            f"[{'JOGADOR' if m['role'] == 'user' else 'MESTRE'}]: {m['content'][:500]}"
            for m in historico[-40:]
        )

        pv_pct = f"{ficha['pv_atual']}/{ficha['pv_max']}"
        pe_pct = f"{ficha['pe_atual']}/{ficha['pe_max']}"
        san_pct = f"{ficha['san_atual']}/{ficha['san_max']}"
        inventario = ficha.get("inventario", [])
        inv_str = ", ".join(inventario) if inventario else "Vazio"

        prompt_relatorio = f"""Você é um analista do Ordo Realitas redigindo um RELATÓRIO DE CAMPO oficial.

DADOS DO AGENTE:
- Nome: {ficha['nome']}
- Classe: {ficha['classe']} | Origem: {ficha['origem']} | NEX: {ficha['nex']}%
- Status: ❤️ {pv_pct} PV | 🔵 {pe_pct} PE | 🧠 {san_pct} SAN
- Inventário: {inv_str}

MISSÃO: "{aventura['titulo']}"

AMEAÇAS REGISTRADAS:
{lista_inimigos}

TRANSCRIÇÃO PARCIAL:
{historico_compilado}

Redija um RELATÓRIO DE CAMPO com as seções abaixo em linguagem burocrática-militar:

**[SUMÁRIO EXECUTIVO]** — 2-3 frases sobre a missão.
**[LINHA DO TEMPO]** — 4-7 eventos com timestamps fictícios (ex: "23h14 —").
**[AMEAÇAS IDENTIFICADAS]** — Entidades/inimigos com avaliação de periculosidade.
**[ACHADOS E PISTAS]** — Descobertas relevantes para o Ordo.
**[AVALIAÇÃO PSICOLÓGICA]** — Estado mental baseado na SAN ({san_pct}).
**[RECOMENDAÇÕES]** — 2-3 orientações táticas para o agente.

Máximo 800 palavras. Tom sério e institucional."""

        try:
            resposta = _gemini_client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt_relatorio,
                config=types.GenerateContentConfig(
                    system_instruction=(
                        "Você é um analista sênior do Ordo Realitas. "
                        "Redija relatórios formais em português brasileiro com terminologia militar. "
                        "Seja preciso, sombrio e institucional."
                    ),
                    temperature=0.75,
                    max_output_tokens=2048,
                )
            )
            relatorio = resposta.text
        except Exception as e:
            relatorio = f"*Erro ao gerar relatório: {str(e)[:150]}*\n\nTente novamente em alguns instantes."

        import datetime
        data_atual = datetime.date.today().strftime("%d/%m/%Y")

        embed = discord.Embed(
            title=f"📋 RELATÓRIO DE CAMPO Nº {aventura['id']:04d}",
            description=relatorio[:4096],
            color=0x2C3E50
        )
        embed.set_author(name="ORDO REALITAS — DIVISÃO DE ARQUIVOS", icon_url=interaction.user.display_avatar.url)
        embed.add_field(name="🕵️ Agente", value=f"**{ficha['nome']}** — {ficha['classe']} | NEX {ficha['nex']}%", inline=True)
        embed.add_field(name="📁 Missão", value=f"*{aventura['titulo']}*", inline=True)
        embed.add_field(name="📅 Data", value=data_atual, inline=True)
        embed.add_field(
            name="📊 Estado do Agente",
            value=(
                f"❤️ PV: {pv_pct} | 🔵 PE: {pe_pct} | 🧠 SAN: {san_pct}\n"
                f"🎒 Itens: {len(inventario)} | ⚔️ Inimigos ativos: {len(inimigos_ativos)}"
            ),
            inline=False
        )
        embed.set_footer(text=f"{FOOTER_TEXT} | CONFIDENCIAL — USO INTERNO DO ORDO REALITAS")
        await interaction.followup.send(embed=embed)

        if len(relatorio) > 4096:
            for chunk in [relatorio[i:i+4096] for i in range(4096, len(relatorio), 4096)]:
                embed_cont = discord.Embed(description=chunk, color=0x2C3E50)
                embed_cont.set_footer(text=f"{FOOTER_TEXT} | CONTINUAÇÃO")
                await interaction.channel.send(embed=embed_cont)

    @app_commands.command(name="convidar", description="Convida um jogador para participar da sua aventura ativa")
    @app_commands.describe(jogador="O jogador que você quer convidar")
    async def convidar(self, interaction: discord.Interaction, jogador: discord.Member):
        user_id = str(interaction.user.id)

        if jogador.id == interaction.user.id:
            await interaction.response.send_message("❌ Você não pode convidar a si mesmo.", ephemeral=True)
            return
        if jogador.bot:
            await interaction.response.send_message("❌ Você não pode convidar um bot.", ephemeral=True)
            return

        aventura = await database.obter_aventura_ativa(user_id)
        if not aventura or aventura["status"] != "ativa":
            await interaction.response.send_message(
                embed=_embed_mestre(
                    "❌ Sem Aventura Ativa",
                    "Você precisa estar liderando uma aventura ativa para convidar alguém.\n"
                    "Use `/aventura` para iniciar uma!"
                ),
                ephemeral=True
            )
            return

        ficha_convidado = await database.obter_personagem(str(jogador.id))
        if not ficha_convidado:
            await interaction.response.send_message(
                embed=_embed_mestre(
                    "❌ Sem Ficha",
                    f"{jogador.display_name} ainda não criou um personagem.\n"
                    "Peça para usar `/ficha` antes de entrar em aventuras!"
                ),
                ephemeral=True
            )
            return

        aventura_convidado = await database.obter_aventura_ativa(str(jogador.id))
        if not aventura_convidado:
            aventura_convidado = await database.obter_aventura_como_membro(str(jogador.id))
        if aventura_convidado:
            await interaction.response.send_message(
                embed=_embed_mestre("❌ Agente em Campo", f"{jogador.display_name} já está em outra aventura ativa."),
                ephemeral=True
            )
            return

        total = await database.contar_membros_aventura(aventura["id"])
        if total >= MAX_MEMBROS_GRUPO:
            await interaction.response.send_message(
                embed=_embed_mestre("❌ Grupo Cheio", f"Sua aventura já tem {MAX_MEMBROS_GRUPO} agentes — capacidade máxima."),
                ephemeral=True
            )
            return

        ficha_lider = await database.obter_personagem(user_id)
        embed = discord.Embed(
            title="📨 Convite para Aventura",
            description=(
                f"{jogador.mention}, o agente **{ficha_lider['nome'] if ficha_lider else interaction.user.display_name}** "
                f"convida você para a aventura:\n\n"
                f"**📖 {aventura['titulo']}**\n\n"
                f"Seu personagem **{ficha_convidado['nome']}** ({ficha_convidado['classe']}) "
                f"entrará em campo junto ao grupo.\n\n"
                f"*O convite expira em 2 minutos.*"
            ),
            color=0x3498DB
        )
        embed.set_footer(text=FOOTER_TEXT)
        view = ConviteView(lider=interaction.user, convidado=jogador, aventura_id=aventura["id"], aventura_titulo=aventura["titulo"])
        await interaction.response.send_message(embed=embed, view=view)

    @app_commands.command(name="sair_aventura", description="Sair de uma aventura em grupo (apenas membros convidados)")
    async def sair_aventura(self, interaction: discord.Interaction):
        user_id = str(interaction.user.id)

        aventura = await database.obter_aventura_ativa(user_id)
        if aventura:
            await interaction.response.send_message(
                embed=_embed_mestre(
                    "❌ Você é o Líder",
                    "Como líder, use **🔚 Encerrar Aventura** no menu `/aventura`.\n\n"
                    "*(Membros convidados saem com este comando; líderes encerram a aventura.)*"
                ),
                ephemeral=True
            )
            return

        aventura_membro = await database.obter_aventura_como_membro(user_id)
        if not aventura_membro:
            await interaction.response.send_message(
                embed=_embed_mestre("❌ Sem Aventura", "Você não está participando de nenhuma aventura em grupo."),
                ephemeral=True
            )
            return

        ficha = await database.obter_personagem(user_id)
        nome_agente = ficha["nome"] if ficha else interaction.user.display_name

        await database.remover_membro_aventura(aventura_membro["id"], user_id)
        if user_id in self.usuarios_em_aventura:
            del self.usuarios_em_aventura[user_id]

        embed = discord.Embed(
            title="🚪 Agente Retirado de Campo",
            description=(
                f"**{nome_agente}** se retirou da aventura **{aventura_membro['titulo']}**.\n\n"
                "Os demais agentes continuam a missão. Use `/aventura` para iniciar sua própria aventura."
            ),
            color=0x888888
        )
        embed.set_footer(text=FOOTER_TEXT)
        await interaction.response.send_message(embed=embed)


async def setup(bot):
    await bot.add_cog(AventuraCog(bot))