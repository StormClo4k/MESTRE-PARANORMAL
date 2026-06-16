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

# Regex para status solo: [STATUS: PV=-3 SAN=-5]
STATUS_REGEX = re.compile(
    r'\[STATUS:([^\]]+)\]', re.IGNORECASE
)
# Regex para status de grupo: [STATUS:Nome PV=-3 SAN=-5]
GROUP_STATUS_REGEX = re.compile(
    r'\[STATUS:([^\s\]]+)\s+([^\]]*)\]', re.IGNORECASE
)
MUDANCA_REGEX = re.compile(
    r'(PV|PE|SAN)=([+-]?\d+)', re.IGNORECASE
)
MAX_MEMBROS_GRUPO = 4


def _embed_mestre(titulo: str, descricao: str) -> discord.Embed:
    """Cria embed no estilo do Mestre Paranormal"""
    embed = discord.Embed(title=titulo, description=descricao, color=COR_EMBED)
    embed.set_footer(text=FOOTER_TEXT)
    return embed


def embed_acoes_rapidas(eh_grupo: bool = False) -> discord.Embed:
    """Painel compacto com os comandos disponíveis após cada narração do Mestre"""
    embed = discord.Embed(
        title="📋 O que fazer agora?",
        color=0x1a1a2e
    )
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
        return resposta.text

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


def extrair_e_limpar_status(texto: str) -> tuple[str, dict]:
    """
    Extrai atualizações de status do texto e retorna o texto limpo + mudanças.
    Formato esperado: [STATUS: PV=-3 PE=-1 SAN=-5]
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
        avisos.append(f"🔵 PE: {ficha['pe_atual']} → **{pe}**")

    if "SAN" in mudancas:
        san = max(0, min(ficha["san_max"], san + mudancas["SAN"]))
        if mudancas["SAN"] < 0:
            avisos.append(f"🧠 SAN: {ficha['san_atual']} → **{san}**")
        else:
            avisos.append(f"🧠 SAN recuperada: {ficha['san_atual']} → **{san}**")

    await database.atualizar_status_personagem(user_id, pv, pe, san)

    # Avisos de estado crítico
    if pv == 0:
        avisos.append("💀 **PERSONAGEM INCONSCIENTE!** PV chegou a 0.")
    elif pv <= ficha["pv_max"] // 4:
        avisos.append("⚠️ Estado crítico! PV muito baixo.")

    if san <= 0:
        avisos.append("🌀 **ENLOUQUECENDO!** Sanidade perdida completamente.")
    elif san <= ficha["san_max"] // 4:
        avisos.append("😰 Sinais de enlouquecimento... Sanidade crítica.")

    return "\n".join(avisos)


# ─── VIEW DE CONVITE DE GRUPO ────────────────────────────────────────────────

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
            await interaction.response.send_message(
                "Apenas o convidado pode aceitar este convite.", ephemeral=True
            )
            return
        if self.respondido:
            return
        self.respondido = True
        self.stop()

        # Verifica se convidado já está em outra aventura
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

        # Verifica capacidade do grupo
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
            await interaction.response.send_message(
                "❌ Não foi possível adicionar ao grupo. Tente novamente.", ephemeral=True
            )

    @discord.ui.button(label="❌ Recusar", style=discord.ButtonStyle.secondary)
    async def recusar(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.convidado.id:
            await interaction.response.send_message(
                "Apenas o convidado pode recusar este convite.", ephemeral=True
            )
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


# ─── VIEW DO MENU PRINCIPAL ───────────────────────────────────────────────────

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


# ─── COG ─────────────────────────────────────────────────────────────────────

class AventuraCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # Rastreia usuários em aventura ativa: user_id -> aventura_id
        self.usuarios_em_aventura: dict[str, int] = {}

    @app_commands.command(name="aventura", description="Menu de aventuras do Mestre Paranormal")
    async def aventura(self, interaction: discord.Interaction):
        """Exibe o menu principal de aventuras"""
        # Verifica se tem ficha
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
        # Verifica se é membro de aventura de outro jogador
        aventura_como_membro = None
        if not aventura_ativa:
            aventura_como_membro = await database.obter_aventura_como_membro(str(interaction.user.id))

        aventura_exibida = aventura_ativa or aventura_como_membro

        # Monta info do grupo se houver aventura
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
            papel = next((m["papel"] for m in membros if m["discord_user_id"] == str(interaction.user.id)), "membro")
            if aventura_como_membro:
                lider = interaction.guild.get_member(int(aventura_exibida["discord_user_id"])) if interaction.guild else None
                info_grupo += f"\n*(você foi convidado por {lider.display_name if lider else 'outro jogador'})*"

        embed = _embed_mestre(
            "🌑 Mestre Paranormal — Menu de Aventuras",
            f"**{ficha['nome']}** — {ficha['classe']} | NEX {ficha['nex']}%\n\n"
            + (
                f"📖 Aventura em andamento: **{aventura_exibida['titulo']}**\n"
                f"Status: {aventura_exibida['status'].capitalize()}{info_grupo}\n\n"
                if aventura_exibida else
                "*Nenhuma aventura ativa no momento.*\n\n"
            )
            + "O que deseja fazer?"
        )

        view = MenuAventuraView(
            self, str(interaction.user.id), aventura_ativa is not None
        )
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
            msg = await canal.send(embed=embed, view=view)
            await view.wait()

            if not view.resposta:
                await canal.send(embed=_embed_mestre(
                    "↩️ Operação Cancelada",
                    "Sua aventura atual continua. Continue narrando suas ações!"
                ))
                return

            # Encerra a aventura anterior
            await database.encerrar_aventura(aventura_ativa["id"])
            if user_id in self.usuarios_em_aventura:
                del self.usuarios_em_aventura[user_id]

        ficha = await database.obter_personagem(user_id)

        # Gera título temático via Gemini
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

        # Cria o registro no banco
        aventura_id = await database.criar_aventura(user_id, titulo)
        self.usuarios_em_aventura[user_id] = aventura_id

        # Gera narração de abertura
        system_prompt = montar_prompt(ficha, [])
        abertura = await chamar_gemini(
            system_prompt,
            f"Inicie uma nova aventura de Ordem Paranormal para o personagem {ficha['nome']}, "
            f"um {ficha['origem']} que se tornou {ficha['classe']}. "
            "Crie um cenário imersivo no Brasil contemporâneo com um mistério paranormal urgente. "
            "Narre em segunda pessoa (você) e termine com uma situação que exija uma decisão imediata."
        )

        # Salva a abertura no histórico
        await database.adicionar_mensagem_historico(aventura_id, "assistant", abertura)

        embed_abertura = discord.Embed(
            title=f"📖 {titulo}",
            description=abertura[:4096],
            color=COR_EMBED
        )
        embed_abertura.set_footer(
            text=f"{FOOTER_TEXT} | Aventura iniciada | Digite suas ações para continuar"
        )
        await canal.send(embed=embed_abertura)
        await canal.send(embed=embed_acoes_rapidas())

        # Ativa a aventura (garante status ativo)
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

        # Gera um resumo do ponto atual
        system_prompt = montar_prompt(ficha, historico)
        retomada = await chamar_gemini(
            system_prompt,
            "O jogador retornou à aventura. Faça um breve resumo do que aconteceu até agora "
            "(2-3 frases) e reapresente a situação atual onde paramos, de forma imersiva. "
            "Termine com a situação atual e o que o personagem precisa decidir."
        )

        await database.adicionar_mensagem_historico(aventura["id"], "assistant", retomada)

        embed = discord.Embed(
            title=f"▶️ Retomando: {aventura['titulo']}",
            description=retomada[:4096],
            color=COR_EMBED
        )
        embed.set_footer(text=f"{FOOTER_TEXT} | Continue digitando suas ações")
        await canal.send(embed=embed)
        await canal.send(embed=embed_acoes_rapidas())

    async def encerrar_aventura_atual(self, interaction: discord.Interaction):
        """Encerra a aventura ativa com um resumo épico"""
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

        # Gera resumo épico
        system_prompt = montar_prompt(ficha, historico)
        resumo = await chamar_gemini(
            system_prompt,
            "Esta aventura foi encerrada. Crie um resumo épico e conclusivo do que aconteceu, "
            "destacando as escolhas mais marcantes do personagem, os perigos enfrentados e "
            "o desfecho final. Escreva como uma crônica que seria registrada nos arquivos do "
            "Ordo Realitas. Seja dramático e honre o esforço do agente."
        )

        await database.encerrar_aventura(aventura["id"])
        await database.remover_todos_membros_aventura(aventura["id"])
        if user_id in self.usuarios_em_aventura:
            del self.usuarios_em_aventura[user_id]

        embed = discord.Embed(
            title=f"🔚 Fim de: {aventura['titulo']}",
            description=resumo[:4096],
            color=COR_EMBED
        )
        embed.set_footer(text=f"{FOOTER_TEXT} | Aventura concluída")
        await canal.send(embed=embed)

        # Exibe menu novamente
        menu_embed = _embed_mestre(
            "🌑 De Volta ao Início",
            "A aventura chegou ao fim. Use `/aventura` para começar uma nova!"
        )
        await canal.send(embed=menu_embed)

    @app_commands.command(
        name="resumo",
        description="Gera um relatório de campo do Ordo Realitas com o histórico da aventura atual"
    )
    async def resumo(self, interaction: discord.Interaction):
        """
        Pede ao Gemini um resumo narrativo da sessão no formato de relatório
        oficial do Ordo Realitas — eventos, descobertas, ameaças e estado do agente.
        """
        user_id = str(interaction.user.id)

        ficha = await database.obter_personagem(user_id)
        if not ficha:
            await interaction.response.send_message(
                embed=_embed_mestre(
                    "❌ Sem Ficha",
                    "Use `/ficha` para criar seu personagem primeiro."
                ),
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

        # Busca inimigos da aventura
        inimigos_ativos  = await database.listar_inimigos_ativos(aventura["id"])
        todos_inimigos   = await database.listar_todos_inimigos(aventura["id"])
        derrotados = [i for i in todos_inimigos if i["derrotado"]]

        # Monta lista de inimigos para o contexto
        lista_inimigos = ""
        if todos_inimigos:
            linhas = []
            for i in todos_inimigos:
                estado = "✅ Derrotado" if i["derrotado"] else f"⚔️ Ativo ({i['pv_atual']}/{i['pv_max']} PV)"
                linhas.append(f"- {i['nome']}: {estado}")
            lista_inimigos = "\n".join(linhas)
        else:
            lista_inimigos = "Nenhum inimigo registrado até o momento."

        # Compila o histórico para o prompt (últimas 40 mensagens para não extrapolar contexto)
        historico_compilado = "\n\n".join(
            f"[{'JOGADOR' if m['role'] == 'user' else 'MESTRE'}]: {m['content'][:500]}"
            for m in historico[-40:]
        )

        # Status atual
        pv_pct  = f"{ficha['pv_atual']}/{ficha['pv_max']}"
        pe_pct  = f"{ficha['pe_atual']}/{ficha['pe_max']}"
        san_pct = f"{ficha['san_atual']}/{ficha['san_max']}"

        inventario = ficha.get("inventario", [])
        inv_str = ", ".join(inventario) if inventario else "Vazio"

        prompt_relatorio = f"""Você é um analista do Ordo Realitas redigindo um RELATÓRIO DE CAMPO oficial após debriefing com o agente.

DADOS DO AGENTE:
- Nome: {ficha['nome']}
- Classe: {ficha['classe']} | Origem: {ficha['origem']} | NEX: {ficha['nex']}%
- Status: ❤️ {pv_pct} PV | 🔵 {pe_pct} PE | 🧠 {san_pct} SAN
- Inventário: {inv_str}

MISSÃO: "{aventura['titulo']}"

AMEAÇAS REGISTRADAS:
{lista_inimigos}

TRANSCRIÇÃO PARCIAL DA MISSÃO:
{historico_compilado}

Redija um RELATÓRIO DE CAMPO completo e oficial do Ordo Realitas com as seguintes seções. Use linguagem burocrática-militar mesclada com terror investigativo:

**[SUMÁRIO EXECUTIVO]**
2-3 frases descrevendo a missão e seu estado atual.

**[LINHA DO TEMPO — EVENTOS PRINCIPAIS]**
Lista cronológica com 4-7 eventos mais significativos que ocorreram, em ordem.
Use marcadores com timestamps fictícios (ex: "23h14 —").

**[ENTIDADES E AMEAÇAS IDENTIFICADAS]**
Descreva as ameaças encontradas (inimigos, entidades, fenômenos) com avaliação de periculosidade.
Se não houver inimigos ainda, especule sobre ameaças potenciais com base na narrativa.

**[ACHADOS E PISTAS]**
Liste descobertas, pistas e informações coletadas que podem ser relevantes para investigações futuras do Ordo.

**[AVALIAÇÃO PSICOLÓGICA DO AGENTE]**
Com base no estado de SAN ({san_pct}), avalie brevemente o estado mental do agente.

**[RECOMENDAÇÕES DA COORDENAÇÃO]**
2-3 orientações táticas para o agente prosseguir com base no que foi descoberto.

Mantenha o tom sério e institucional do Ordo Realitas. Máximo 800 palavras no total."""

        system_prompt_relatorio = (
            "Você é um analista sênior do Ordo Realitas, organização secreta que combate o paranormal. "
            "Redija relatórios formais em português brasileiro com terminologia militar e investigativa. "
            "Seja preciso, sombrio e institucional."
        )

        try:
            resposta = _gemini_client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt_relatorio,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt_relatorio,
                    temperature=0.75,
                    max_output_tokens=2048,
                )
            )
            relatorio = resposta.text
        except Exception as e:
            relatorio = (
                f"*Erro ao gerar relatório: {str(e)[:150]}*\n\n"
                "Tente novamente em alguns instantes."
            )

        # Formata o embed com o relatório
        import datetime
        data_atual = datetime.date.today().strftime("%d/%m/%Y")

        embed = discord.Embed(
            title=f"📋 RELATÓRIO DE CAMPO Nº {aventura['id']:04d}",
            description=relatorio[:4096],
            color=0x2C3E50
        )
        embed.set_author(
            name="ORDO REALITAS — DIVISÃO DE ARQUIVOS",
            icon_url=interaction.user.display_avatar.url
        )
        embed.add_field(
            name="🕵️ Agente",
            value=f"**{ficha['nome']}** — {ficha['classe']} | NEX {ficha['nex']}%",
            inline=True
        )
        embed.add_field(
            name="📁 Missão",
            value=f"*{aventura['titulo']}*",
            inline=True
        )
        embed.add_field(
            name="📅 Data do Relatório",
            value=data_atual,
            inline=True
        )
        embed.add_field(
            name="📊 Estado Atual do Agente",
            value=(
                f"❤️ PV: {pv_pct} | 🔵 PE: {pe_pct} | 🧠 SAN: {san_pct}\n"
                f"🎒 Itens: {len(inventario)} | ⚔️ Inimigos ativos: {len(inimigos_ativos)}"
            ),
            inline=False
        )
        embed.set_footer(
            text=f"{FOOTER_TEXT} | CONFIDENCIAL — USO INTERNO DO ORDO REALITAS"
        )

        await interaction.followup.send(embed=embed)

        # Se o relatório for muito longo, envia o excesso em embeds adicionais
        if len(relatorio) > 4096:
            restante = relatorio[4096:]
            chunks = [restante[i:i+4096] for i in range(0, len(restante), 4096)]
            for chunk in chunks:
                embed_cont = discord.Embed(
                    description=chunk,
                    color=0x2C3E50
                )
                embed_cont.set_footer(
                    text=f"{FOOTER_TEXT} | CONFIDENCIAL — CONTINUAÇÃO"
                )
                await interaction.channel.send(embed=embed_cont)

    @app_commands.command(name="jogar", description="Envie sua ação durante uma aventura ativa")
    @app_commands.describe(acao="O que você faz? Descreva a ação do seu personagem")
    async def jogar(self, interaction: discord.Interaction, acao: str):
        """
        Comando principal de jogo — suporta solo e grupo.
        O jogador usa /jogar <acao>; em grupo o Mestre narra levando todos em conta.
        """
        user_id = str(interaction.user.id)

        # Verifica se tem ficha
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

        # Localiza aventura — primeiro como líder, depois como membro convidado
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

        # Defer pois o Gemini pode demorar
        await interaction.response.defer()

        # Salva a ação no histórico com identificação do agente em grupo
        membros = await database.obter_membros_aventura(aventura_id)
        eh_grupo = len(membros) > 1

        acao_historico = f"[{ficha['nome']}]: {acao}" if eh_grupo else acao
        await database.adicionar_mensagem_historico(aventura_id, "user", acao_historico)

        # Recarrega histórico atualizado
        aventura_atual = await database.obter_aventura_ativa(aventura["discord_user_id"])
        if not aventura_atual:
            aventura_atual = await database.obter_aventura_como_membro(user_id)
        historico = aventura_atual["historico"] if aventura_atual else []

        # Monta prompt e chama Gemini
        if eh_grupo:
            # Coleta fichas de todos os membros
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

        # Extrai e aplica mudanças de status
        if eh_grupo:
            resposta_limpa, mudancas_grupo = extrair_status_grupo(resposta_bruta)
        else:
            resposta_limpa, mudancas_solo = extrair_e_limpar_status(resposta_bruta)
            mudancas_grupo = {ficha["nome"].lower(): mudancas_solo} if mudancas_solo else {}

        # Salva a resposta do Mestre no histórico
        await database.adicionar_mensagem_historico(aventura_id, "assistant", resposta_limpa)

        # Aplica mudanças de status para cada agente afetado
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

        # Mostra a ação do jogador como contexto
        embed_acao = discord.Embed(
            description=f"**{ficha['nome']} →** {acao}",
            color=0x5865F2
        )
        await interaction.followup.send(embed=embed_acao)

        # Divide e envia a narração do Mestre
        chunks = [resposta_limpa[i:i+4096] for i in range(0, len(resposta_limpa), 4096)]
        for idx, chunk in enumerate(chunks):
            embed = discord.Embed(description=chunk, color=COR_EMBED)
            if idx == 0:
                embed.set_author(name="⚫ Mestre Paranormal")
            if idx == len(chunks) - 1:
                embed.set_footer(text=FOOTER_TEXT)
            await interaction.channel.send(embed=embed)

        # Envia atualização de status se necessário
        if partes_status:
            # Busca fichas atualizadas para exibir status atual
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

    @app_commands.command(name="convidar", description="Convida um jogador para participar da sua aventura ativa")
    @app_commands.describe(jogador="O jogador que você quer convidar")
    async def convidar(self, interaction: discord.Interaction, jogador: discord.Member):
        """Envia convite com botões Accept/Decline para outro jogador entrar na aventura"""
        user_id = str(interaction.user.id)

        # Validações básicas
        if jogador.id == interaction.user.id:
            await interaction.response.send_message(
                "❌ Você não pode convidar a si mesmo.", ephemeral=True
            )
            return
        if jogador.bot:
            await interaction.response.send_message(
                "❌ Você não pode convidar um bot.", ephemeral=True
            )
            return

        # Quem convida precisa ter aventura ativa como líder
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

        # Convidado precisa ter ficha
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

        # Convidado não pode estar em outra aventura
        aventura_convidado = await database.obter_aventura_ativa(str(jogador.id))
        if not aventura_convidado:
            aventura_convidado = await database.obter_aventura_como_membro(str(jogador.id))
        if aventura_convidado:
            await interaction.response.send_message(
                embed=_embed_mestre(
                    "❌ Agente em Campo",
                    f"{jogador.display_name} já está em outra aventura ativa."
                ),
                ephemeral=True
            )
            return

        # Verifica limite do grupo
        total = await database.contar_membros_aventura(aventura["id"])
        if total >= MAX_MEMBROS_GRUPO:
            await interaction.response.send_message(
                embed=_embed_mestre(
                    "❌ Grupo Cheio",
                    f"Sua aventura já tem {MAX_MEMBROS_GRUPO} agentes — capacidade máxima."
                ),
                ephemeral=True
            )
            return

        ficha_lider = await database.obter_personagem(user_id)
        embed = discord.Embed(
            title="📨 Convite para Aventura",
            description=(
                f"{jogador.mention}, o agente **{ficha_lider['nome'] if ficha_lider else interaction.user.display_name}** "
                f"convida você para participar da aventura:\n\n"
                f"**📖 {aventura['titulo']}**\n\n"
                f"Seu personagem **{ficha_convidado['nome']}** ({ficha_convidado['classe']}) "
                f"entrará em campo junto ao grupo.\n\n"
                f"*O convite expira em 2 minutos.*"
            ),
            color=0x3498DB
        )
        embed.set_footer(text=FOOTER_TEXT)

        view = ConviteView(
            lider=interaction.user,
            convidado=jogador,
            aventura_id=aventura["id"],
            aventura_titulo=aventura["titulo"]
        )
        await interaction.response.send_message(embed=embed, view=view)

    @app_commands.command(name="sair_aventura", description="Sair de uma aventura em grupo (apenas membros convidados)")
    async def sair_aventura(self, interaction: discord.Interaction):
        """Permite que um membro convidado saia da aventura sem encerrá-la"""
        user_id = str(interaction.user.id)

        # Só funciona para membros convidados, não para o líder
        aventura = await database.obter_aventura_ativa(user_id)
        if aventura:
            await interaction.response.send_message(
                embed=_embed_mestre(
                    "❌ Você é o Líder",
                    "Como líder da aventura, você não pode simplesmente sair — "
                    "use **🔚 Encerrar Aventura** no menu `/aventura` se quiser terminar a sessão.\n\n"
                    "*(Membros convidados saem com este comando; líderes encerram a aventura.)*"
                ),
                ephemeral=True
            )
            return

        aventura_membro = await database.obter_aventura_como_membro(user_id)
        if not aventura_membro:
            await interaction.response.send_message(
                embed=_embed_mestre(
                    "❌ Sem Aventura",
                    "Você não está participando de nenhuma aventura em grupo no momento."
                ),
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
