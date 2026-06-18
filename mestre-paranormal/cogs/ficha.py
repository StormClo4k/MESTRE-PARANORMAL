"""
Cog de ficha de personagem — comandos /ficha, /verficha e /status
Fluxo interativo via DM para criação e visualização de fichas
Baseado no sistema oficial Ordem Paranormal RPG v1.3
"""
import discord
from discord import app_commands
from discord.ext import commands
import asyncio
import database
from config import COR_EMBED, FOOTER_TEXT
from classes import CLASSES as DADOS_CLASSES, calcular_stats_base, calcular_ganhos_nex, resumo_habilidades_para_gemini

# ─── DADOS DO SISTEMA ─────────────────────────────────────────────────────────

ORIGENS = [
    "Acadêmico", "Artista", "Criminoso", "Cultista", "Executivo",
    "Militar", "Ocultista", "Operário", "Religioso",
    "Servidor Público", "Universitário"
]

CLASSES = ["Combatente", "Especialista", "Ocultista"]

ATRIBUTOS = ["Agilidade", "Força", "Intelecto", "Presença", "Vigor"]

PERICIAS_POR_CLASSE = {
    "Combatente": [
        "Atletismo", "Luta", "Pontaria", "Fortitude",
        "Reflexos", "Intimidação", "Sobrevivência", "Tática",
        "Iniciativa", "Percepção"
    ],
    "Especialista": [
        "Furtividade", "Tecnologia", "Medicina", "Enganação",
        "Investigação", "Percepção", "Pilotagem", "Crime",
        "Atletismo", "Atualidades"
    ],
    "Ocultista": [
        "Ocultismo", "Vontade", "Misticismo", "Intuição",
        "Persuasão", "Investigação", "Adivinhação", "Enganação",
        "Intimidação", "Percepção"
    ]
}

PERICIAS_POR_ORIGEM = {
    "Acadêmico": ["Ciências", "Investigação", "Percepção", "Persuasão", "Medicina", "Tecnologia", "Humanidades", "Idiomas"],
    "Artista": ["Artes", "Persuasão", "Enganação", "Percepção", "Empatia", "Reflexos", "Furtividade", "Humanidades"],
    "Criminoso": ["Furtividade", "Enganação", "Crime", "Luta", "Intimidação", "Pilotagem", "Ladinagem", "Reflexos"],
    "Cultista": ["Ocultismo", "Misticismo", "Persuasão", "Enganação", "Intuição", "Vontade", "Humanidades", "Investigação"],
    "Executivo": ["Persuasão", "Enganação", "Intimidação", "Finanças", "Tecnologia", "Investigação", "Liderança", "Etiqueta"],
    "Militar": ["Tática", "Atletismo", "Pontaria", "Sobrevivência", "Fortitude", "Luta", "Medicina", "Pilotagem"],
    "Ocultista": ["Ocultismo", "Misticismo", "Vontade", "Intuição", "Adivinhação", "Humanidades", "Persuasão", "Investigação"],
    "Operário": ["Atletismo", "Fortitude", "Ofícios", "Pilotagem", "Sobrevivência", "Luta", "Reflexos", "Tecnologia"],
    "Religioso": ["Persuasão", "Empatia", "Intuição", "Ocultismo", "Humanidades", "Fortitude", "Liderança", "Medicina"],
    "Servidor Público": ["Investigação", "Percepção", "Persuasão", "Tecnologia", "Ciências", "Crime", "Humanidades", "Etiqueta"],
    "Universitário": ["Ciências", "Investigação", "Tecnologia", "Medicina", "Humanidades", "Percepção", "Atletismo", "Idiomas"]
}

DESCRICAO_CLASSES = {
    "Combatente": (
        "**Combatente** ⚔️\n"
        "Treinado para lutar com todo tipo de armas. Enfrenta os perigos de frente.\n"
        "PV alto, combate físico superior.\n"
        "Habilidade especial: **Ataque Especial** (gasta PE para bônus em ataque/dano)"
    ),
    "Especialista": (
        "**Especialista** 🔍\n"
        "Confia em esperteza e conhecimento técnico. Resolve problemas com inteligência.\n"
        "Versátil, muitas perícias, bom em investigação.\n"
        "Habilidade especial: **Eclético** (2 PE = treinado em qualquer perícia) e **Perito** (bônus em dados)"
    ),
    "Ocultista": (
        "**Ocultista** 🔮\n"
        "Domina rituais e poderes paranormais. Conhece o Outro Lado.\n"
        "PE alto, SAN alta, poder mágico superior.\n"
        "Habilidade especial: **Rituais** (poderes paranormais de 1º a 4º círculo)"
    ),
}


def calcular_status_inicial(atributos: dict, classe: str) -> dict:
    """Calcula PV, PE e SAN iniciais usando as regras oficiais v1.3"""
    vigor = atributos.get("Vigor", 1)
    presenca = atributos.get("Presença", 1)

    bases = {
        "Combatente": {"pv": 20, "pe": 2,  "san": 12},
        "Especialista": {"pv": 16, "pe": 3,  "san": 16},
        "Ocultista":   {"pv": 12, "pe": 4,  "san": 20},
    }

    b = bases[classe]
    return {
        "pv":  b["pv"] + vigor,
        "pe":  b["pe"] + presenca,
        "san": b["san"],
    }


def _barra(atual: int, maximo: int, tamanho: int = 8) -> str:
    cheio = int((atual / maximo) * tamanho) if maximo > 0 else 0
    return "█" * cheio + "░" * (tamanho - cheio)


def _estrelas(valor: int, maximo: int = 5) -> str:
    return "⭐" * valor + "○" * (maximo - valor)


# ─── VIEWS ────────────────────────────────────────────────────────────────────

class SeletorOrigem(discord.ui.View):
    def __init__(self, timeout=120):
        super().__init__(timeout=timeout)
        self.escolha = None
        options = [discord.SelectOption(label=o, value=o) for o in ORIGENS]
        select = discord.ui.Select(
            placeholder="Escolha sua Origem...", options=options)
        select.callback = self._callback
        self.add_item(select)

    async def _callback(self, interaction: discord.Interaction):
        self.escolha = interaction.data["values"][0]
        await interaction.response.defer()
        self.stop()


class SeletorClasse(discord.ui.View):
    def __init__(self, timeout=120):
        super().__init__(timeout=timeout)
        self.escolha = None
        options = [discord.SelectOption(label=c, value=c) for c in CLASSES]
        select = discord.ui.Select(
            placeholder="Escolha sua Classe...", options=options)
        select.callback = self._callback
        self.add_item(select)

    async def _callback(self, interaction: discord.Interaction):
        self.escolha = interaction.data["values"][0]
        await interaction.response.defer()
        self.stop()


class SeletorPericias(discord.ui.View):
    def __init__(self, pericias_disponiveis: list, quantidade: int, timeout=120):
        super().__init__(timeout=timeout)
        self.escolha = None
        opcoes = pericias_disponiveis[:25]
        options = [discord.SelectOption(label=p, value=p) for p in opcoes]
        select = discord.ui.Select(
            placeholder=f"Escolha {quantidade} perícia(s)...",
            options=options,
            min_values=quantidade,
            max_values=quantidade
        )
        select.callback = self._callback
        self.add_item(select)

    async def _callback(self, interaction: discord.Interaction):
        self.escolha = interaction.data["values"]
        await interaction.response.defer()
        self.stop()


class ConfirmacaoView(discord.ui.View):
    def __init__(self, timeout=60):
        super().__init__(timeout=timeout)
        self.resposta = None

    @discord.ui.button(label="✅ Sim", style=discord.ButtonStyle.success)
    async def sim(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.resposta = True
        await interaction.response.defer()
        self.stop()

    @discord.ui.button(label="❌ Não", style=discord.ButtonStyle.danger)
    async def nao(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.resposta = False
        await interaction.response.defer()
        self.stop()


# ─── COG ──────────────────────────────────────────────────────────────────────

class FichaCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def _embed(self, titulo: str, descricao: str) -> discord.Embed:
        embed = discord.Embed(
            title=titulo, description=descricao, color=COR_EMBED)
        embed.set_footer(text=FOOTER_TEXT)
        return embed

    @app_commands.command(name="ficha", description="Cria ou atualiza sua ficha de personagem de Ordem Paranormal")
    async def ficha(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            "📜 Iniciando criação de ficha... Verifique suas DMs!", ephemeral=True
        )
        dm = await interaction.user.create_dm()

        ficha_existente = await database.obter_personagem(str(interaction.user.id))
        if ficha_existente:
            view = ConfirmacaoView()
            await dm.send(
                embed=self._embed(
                    "⚠️ Ficha Existente",
                    f"Você já possui uma ficha para **{ficha_existente['nome']}**.\n"
                    "Deseja sobrescrever com uma nova ficha?"
                ),
                view=view
            )
            await view.wait()
            if not view.resposta:
                await dm.send(embed=self._embed(
                    "✅ Operação Cancelada",
                    "Sua ficha atual foi mantida. Use `/verficha` para visualizá-la."
                ))
                return

        def check_dm(m):
            return m.author == interaction.user and isinstance(m.channel, discord.DMChannel)

        # ── Passo 1: Nome ──────────────────────────────────────────────────────
        await dm.send(embed=self._embed(
            "📝 Criação de Ficha — Passo 1/6",
            "**Qual é o nome do seu personagem?**\nDigite o nome a seguir:"
        ))
        try:
            msg = await self.bot.wait_for("message", check=check_dm, timeout=120)
            nome = msg.content.strip() or "Agente Desconhecido"
        except asyncio.TimeoutError:
            await dm.send("⏰ Tempo esgotado. Use `/ficha` novamente.")
            return

        # ── Passo 2: Origem ────────────────────────────────────────────────────
        view_origem = SeletorOrigem()
        await dm.send(
            embed=self._embed(
                "📝 Criação de Ficha — Passo 2/6",
                "**Qual é a Origem do seu personagem?**\n"
                "Define seu histórico antes do Ordo Realitas e concede **2 perícias treinadas**."
            ),
            view=view_origem
        )
        await view_origem.wait()
        if not view_origem.escolha:
            await dm.send("⏰ Tempo esgotado.")
            return
        origem = view_origem.escolha

        # ── Passo 3: Classe ────────────────────────────────────────────────────
        descricao = "\n\n".join(DESCRICAO_CLASSES.values())
        view_classe = SeletorClasse()
        await dm.send(
            embed=self._embed(
                "📝 Criação de Ficha — Passo 3/6",
                f"**Qual é a Classe do seu personagem?**\n\n{descricao}"
            ),
            view=view_classe
        )
        await view_classe.wait()
        if not view_classe.escolha:
            await dm.send("⏰ Tempo esgotado.")
            return
        classe = view_classe.escolha

        # ── Passo 4: Atributos ─────────────────────────────────────────────────
        await dm.send(embed=self._embed(
            "📝 Criação de Ficha — Passo 4/6",
            "**Distribua 15 pontos entre os 5 atributos** (mínimo 1 cada):\n\n"
            "• **Agilidade** — Velocidade, esquiva e precisão à distância\n"
            "• **Força** — Poder físico e dano corpo a corpo\n"
            "• **Intelecto** — Raciocínio, memória e perícias técnicas\n"
            "• **Presença** — Carisma, vontade e PE inicial\n"
            "• **Vigor** — Saúde e PV inicial\n\n"
            "**Digite os valores separados por vírgula** (AGI, FOR, INT, PRE, VIG):\n"
            "Exemplo: `3,2,4,3,3`"
        ))

        atributos = {}
        while True:
            try:
                msg = await self.bot.wait_for("message", check=check_dm, timeout=120)
                valores = [int(v.strip()) for v in msg.content.split(",")]
                if len(valores) != 5:
                    await dm.send("❌ Forneça exatamente 5 valores separados por vírgula.")
                    continue
                if any(v < 1 for v in valores):
                    await dm.send("❌ Cada atributo deve ter pelo menos 1 ponto.")
                    continue
                if any(v > 5 for v in valores):
                    await dm.send("❌ Nenhum atributo pode ultrapassar 5.")
                    continue
                if sum(valores) != 15:
                    await dm.send(f"❌ Os valores somam **{sum(valores)}**. O total deve ser **15**.")
                    continue
                atributos = dict(zip(ATRIBUTOS, valores))
                break
            except ValueError:
                await dm.send("❌ Digite apenas números separados por vírgula. Ex: `3,2,4,3,3`")
            except asyncio.TimeoutError:
                await dm.send("⏰ Tempo esgotado.")
                return

        # ── Passo 5: Perícias da Classe ────────────────────────────────────────
        pool_classe = PERICIAS_POR_CLASSE[classe]
        view_pc = SeletorPericias(pool_classe, 2)
        await dm.send(
            embed=self._embed(
                "📝 Criação de Ficha — Passo 5/6 — Perícias de Classe",
                f"**Escolha 2 perícias de {classe}:**\n"
                "Refletem o treinamento especializado da sua classe. Concedem **+5** nos testes."
            ),
            view=view_pc
        )
        await view_pc.wait()
        if not view_pc.escolha:
            await dm.send("⏰ Tempo esgotado.")
            return
        pericias_classe = view_pc.escolha

        # ── Passo 6: Perícias da Origem ────────────────────────────────────────
        pool_origem = [p for p in PERICIAS_POR_ORIGEM[origem]
                       if p not in pericias_classe]
        if len(pool_origem) < 2:
            pool_origem = PERICIAS_POR_ORIGEM[origem]

        view_po = SeletorPericias(pool_origem, 2)
        await dm.send(
            embed=self._embed(
                "📝 Criação de Ficha — Passo 6/6 — Perícias de Origem",
                f"**Escolha 2 perícias da origem {origem}:**\n"
                "Refletem sua vida antes do Ordo Realitas. Você terá **4 perícias** no total."
            ),
            view=view_po
        )
        await view_po.wait()
        if not view_po.escolha:
            await dm.send("⏰ Tempo esgotado.")
            return
        pericias_origem = view_po.escolha

        todas_pericias = list(dict.fromkeys(pericias_classe + pericias_origem))

        # ── Cálculo de Status (regras oficiais v1.3) ───────────────────────────
        status = calcular_status_inicial(atributos, classe)

        dados_ficha = {
            "nome": nome,
            "origem": origem,
            "classe": classe,
            "trilha": "",
            "nex": 5,
            "atributos": atributos,
            "pericias": todas_pericias,
            "pv_max": status["pv"],
            "pv_atual": status["pv"],
            "pe_max": status["pe"],
            "pe_atual": status["pe"],
            "san_max": status["san"],
            "san_atual": status["san"],
            "habilidades": [],
            "inventario": [],
        }

        # ── Confirmação Final ──────────────────────────────────────────────────
        embed_conf = discord.Embed(
            title=f"📋 Ficha de {nome} — Revisão Final",
            description="Confirme os dados antes de salvar:",
            color=COR_EMBED
        )
        embed_conf.add_field(name="🎭 Origem", value=origem, inline=True)
        embed_conf.add_field(name="⚔️ Classe", value=classe, inline=True)
        embed_conf.add_field(name="🔮 NEX", value="5%", inline=True)
        embed_conf.add_field(
            name="📊 Atributos",
            value="\n".join(
                f"**{k}:** {_estrelas(v)} ({v})" for k, v in atributos.items()),
            inline=True
        )
        embed_conf.add_field(
            name="💪 Status Inicial",
            value=(
                f"❤️ PV: **{status['pv']}**\n"
                f"🔵 PE: **{status['pe']}**\n"
                f"🧠 SAN: **{status['san']}**"
            ),
            inline=True
        )
        embed_conf.add_field(
            name=f"🎯 Perícias ({len(todas_pericias)})",
            value=(
                f"**Classe:** {', '.join(pericias_classe)}\n"
                f"**Origem:** {', '.join(pericias_origem)}"
            ),
            inline=False
        )
        embed_conf.set_footer(text=FOOTER_TEXT)

        view_salvar = ConfirmacaoView()
        await dm.send(embed=embed_conf, view=view_salvar)
        await view_salvar.wait()

        if view_salvar.resposta:
            await database.salvar_personagem(str(interaction.user.id), dados_ficha)
            await dm.send(embed=self._embed(
                "✅ Ficha Salva!",
                f"**{nome}** está pronto para enfrentar o paranormal!\n\n"
                f"• Use `/aventura` para iniciar sua jornada\n"
                f"• Use `/verficha` para consultar sua ficha completa\n"
                f"• Use `/subir_nex` para evoluir quando chegar a hora"
            ))
        else:
            await dm.send(embed=self._embed("❌ Cancelado", "Use `/ficha` para tentar novamente."))

    @app_commands.command(name="verficha", description="Exibe sua ficha de personagem completa com habilidades")
    async def verficha(self, interaction: discord.Interaction):
        ficha = await database.obter_personagem(str(interaction.user.id))
        if not ficha:
            await interaction.response.send_message(
                embed=self._embed(
                    "❌ Sem Ficha", "Use `/ficha` para criar seu personagem!"),
                ephemeral=True
            )
            return

        classe = ficha["classe"]
        nex = ficha["nex"]
        trilha = ficha.get("trilha", "") or ""
        habilidades = ficha.get("habilidades", [])
        dados_classe = DADOS_CLASSES.get(classe, {})

        embed = discord.Embed(
            title=f"📋 Ficha de {ficha['nome']}",
            color=COR_EMBED
        )
        embed.set_thumbnail(url=interaction.user.display_avatar.url)

        # Identidade
        embed.add_field(name="🎭 Origem", value=ficha["origem"], inline=True)
        embed.add_field(name="⚔️ Classe", value=classe, inline=True)
        embed.add_field(
            name="🔮 NEX",
            value=f"**{nex}%**" + (f" — {trilha}" if trilha else ""),
            inline=True
        )

        # Atributos
        atributos = ficha.get("atributos", {})
        embed.add_field(
            name="📊 Atributos",
            value="\n".join(
                f"**{k}:** {_estrelas(v)} ({v})" for k, v in atributos.items()),
            inline=True
        )

        # Status com barras
        embed.add_field(
            name="💪 Status",
            value=(
                f"❤️ `{_barra(ficha['pv_atual'], ficha['pv_max'])}` {ficha['pv_atual']}/{ficha['pv_max']} PV\n"
                f"🔵 `{_barra(ficha['pe_atual'], ficha['pe_max'])}` {ficha['pe_atual']}/{ficha['pe_max']} PE\n"
                f"🧠 `{_barra(ficha['san_atual'], ficha['san_max'])}` {ficha['san_atual']}/{ficha['san_max']} SAN"
            ),
            inline=True
        )

        # Perícias
        pericias = ficha.get("pericias", [])
        embed.add_field(
            name=f"🎯 Perícias Treinadas ({len(pericias)})",
            value=", ".join(
                f"**{p}**" for p in pericias) if pericias else "*Nenhuma*",
            inline=False
        )

        # ── Habilidade especial da classe ──────────────────────────────────────
        if classe == "Combatente":
            ataque_esp = dados_classe.get("ataque_especial", {})
            for nex_req, info in sorted(ataque_esp.items(), reverse=True):
                if nex >= nex_req:
                    embed.add_field(
                        name="⚡ Ataque Especial (Habilidade de Classe)",
                        value=(
                            f"**Custo:** {info['pe']} PE\n"
                            f"**Efeito:** {info['bonus']} em ataque OU dano (distribua como quiser)\n"
                            f"*Pode gastar +1 PE por +5 adicional*"
                        ),
                        inline=False
                    )
                    break

        elif classe == "Especialista":
            perito = dados_classe.get("perito", {})
            for nex_req, info in sorted(perito.items(), reverse=True):
                if nex >= nex_req:
                    embed.add_field(
                        name="🎯 Eclético + Perito (Habilidades de Classe)",
                        value=(
                            f"**Eclético:** 2 PE → ser tratado como treinado em qualquer perícia\n"
                            f"**Perito:** {info['pe']} PE → +{info['dado']} em perícias escolhidas"
                        ),
                        inline=False
                    )
                    break

        elif classe == "Ocultista":
            rituais = dados_classe.get("rituais_por_nex", {})
            circulo = 1
            for nex_req, c in sorted(rituais.items(), reverse=True):
                if nex >= nex_req:
                    circulo = c
                    break
            embed.add_field(
                name="🔮 Escolhido pelo Outro Lado (Habilidade de Classe)",
                value=(
                    f"**Rituais até {circulo}º círculo**\n"
                    f"*Acesso: 1º(NEX5) | 2º(NEX25) | 3º(NEX55) | 4º(NEX85)*"
                ),
                inline=False
            )

        # ── Trilha ────────────────────────────────────────────────────────────
        if trilha:
            trilha_dados = dados_classe.get("trilhas", {}).get(trilha, {})
            poderes_trilha = trilha_dados.get("poderes", {})
            poderes_ativos = {n: p for n,
                              p in poderes_trilha.items() if nex >= n}

            if poderes_ativos:
                linhas = []
                for nex_req, (nome_p, desc_p) in sorted(poderes_ativos.items()):
                    linhas.append(
                        f"**{nome_p}** *(NEX {nex_req}%)*\n↳ {desc_p[:120]}{'...' if len(desc_p) > 120 else ''}")
                embed.add_field(
                    name=f"🌟 Trilha: {trilha}",
                    value="\n\n".join(linhas),
                    inline=False
                )

            # Próximo poder da trilha
            proximos = {n: p for n, p in poderes_trilha.items() if nex < n}
            if proximos:
                prox_nex = min(proximos.keys())
                prox_nome, prox_desc = proximos[prox_nex]
                embed.add_field(
                    name=f"🔒 Próximo da Trilha — NEX {prox_nex}%",
                    value=f"**{prox_nome}**\n↳ {prox_desc[:100]}...",
                    inline=False
                )

        # ── Poderes escolhidos ────────────────────────────────────────────────
        if habilidades:
            poderes_todos = dados_classe.get("poderes", {})
            linhas = []
            for hab in habilidades:
                info = poderes_todos.get(hab, {})
                desc = info.get("descricao", "")
                prereq = info.get("prerequisito", "")
                linha = f"**{hab}**"
                if desc:
                    linha += f"\n↳ {desc[:100]}{'...' if len(desc) > 100 else ''}"
                if prereq:
                    linha += f"\n*Pré-req: {prereq}*"
                linhas.append(linha)
            embed.add_field(
                name=f"✅ Poderes Desbloqueados ({len(habilidades)})",
                value="\n\n".join(linhas),
                inline=False
            )

        # Inventário
        inventario = ficha.get("inventario", [])
        if inventario:
            embed.add_field(
                name=f"🎒 Inventário ({len(inventario)} itens)",
                value=", ".join(inventario),
                inline=False
            )

        embed.set_footer(
            text=f"{FOOTER_TEXT} | /habilidades para ver próximos desbloqueios | /status para status rápido")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="status", description="Exibe seu status atual — PV, PE, SAN e habilidades de combate")
    async def status(self, interaction: discord.Interaction):
        """Status rápido focado em combate — PV/PE/SAN + habilidades com custos"""
        ficha = await database.obter_personagem(str(interaction.user.id))
        if not ficha:
            await interaction.response.send_message(
                embed=self._embed(
                    "❌ Sem Ficha", "Use `/ficha` para criar seu personagem!"),
                ephemeral=True
            )
            return

        classe = ficha["classe"]
        nex = ficha["nex"]
        trilha = ficha.get("trilha", "") or ""
        habilidades = ficha.get("habilidades", [])
        dados_classe = DADOS_CLASSES.get(classe, {})

        # Cor baseada no PV
        pv_pct = ficha["pv_atual"] / \
            ficha["pv_max"] if ficha["pv_max"] > 0 else 0
        cor = 0x27AE60 if pv_pct > 0.5 else (
            0xF39C12 if pv_pct > 0.25 else 0x8B0000)

        embed = discord.Embed(
            title=f"📊 Status de {ficha['nome']}",
            description=f"*{classe}* | NEX {nex}%" +
            (f" | Trilha: {trilha}" if trilha else ""),
            color=cor
        )
        embed.set_thumbnail(url=interaction.user.display_avatar.url)

        # Status com barras
        embed.add_field(
            name="💪 Recursos",
            value=(
                f"❤️ `{_barra(ficha['pv_atual'], ficha['pv_max'], 10)}` **{ficha['pv_atual']}/{ficha['pv_max']}** PV\n"
                f"🔵 `{_barra(ficha['pe_atual'], ficha['pe_max'], 10)}` **{ficha['pe_atual']}/{ficha['pe_max']}** PE\n"
                f"🧠 `{_barra(ficha['san_atual'], ficha['san_max'], 10)}` **{ficha['san_atual']}/{ficha['san_max']}** SAN"
            ),
            inline=False
        )

        # ── Habilidades disponíveis com custo de PE ────────────────────────────
        habs_combate = []

        if classe == "Combatente":
            ataque_esp = dados_classe.get("ataque_especial", {})
            for nex_req, info in sorted(ataque_esp.items(), reverse=True):
                if nex >= nex_req:
                    disponivel = ficha["pe_atual"] >= info["pe"]
                    habs_combate.append(
                        f"{'✅' if disponivel else '❌'} **Ataque Especial** — {info['pe']} PE → {info['bonus']} em ataque/dano"
                    )
                    break

        elif classe == "Especialista":
            perito = dados_classe.get("perito", {})
            for nex_req, info in sorted(perito.items(), reverse=True):
                if nex >= nex_req:
                    disp_ecl = ficha["pe_atual"] >= 2
                    disp_per = ficha["pe_atual"] >= info["pe"]
                    habs_combate.append(
                        f"{'✅' if disp_ecl else '❌'} **Eclético** — 2 PE → treinado em qualquer perícia"
                    )
                    habs_combate.append(
                        f"{'✅' if disp_per else '❌'} **Perito** — {info['pe']} PE → +{info['dado']} em perícias"
                    )
                    break

        elif classe == "Ocultista":
            rituais = dados_classe.get("rituais_por_nex", {})
            circulo = 1
            for nex_req, c in sorted(rituais.items(), reverse=True):
                if nex >= nex_req:
                    circulo = c
                    break
            habs_combate.append(
                f"🔮 **Rituais** — até {circulo}º círculo (custo varia por ritual)")

        # Trilha — poderes ativos com custo
        if trilha:
            trilha_dados = dados_classe.get("trilhas", {}).get(trilha, {})
            poderes_trilha = trilha_dados.get("poderes", {})
            for nex_req, (nome_p, desc_p) in sorted(poderes_trilha.items()):
                if nex >= nex_req:
                    # Extrai custo de PE da descrição se existir
                    import re
                    match = re.search(r'(\d+)\s*PE', desc_p)
                    custo = int(match.group(1)) if match else 0
                    disponivel = ficha["pe_atual"] >= custo if custo > 0 else True
                    habs_combate.append(
                        f"{'✅' if disponivel else '❌'} **[{trilha}] {nome_p}**"
                        + (f" — {custo} PE" if custo > 0 else " — passivo")
                    )

        # Poderes escolhidos com custo
        if habilidades:
            poderes_todos = dados_classe.get("poderes", {})
            import re
            for hab in habilidades:
                info = poderes_todos.get(hab, {})
                desc = info.get("descricao", "")
                match = re.search(r'(\d+)\s*PE', desc)
                custo = int(match.group(1)) if match else 0
                disponivel = ficha["pe_atual"] >= custo if custo > 0 else True
                habs_combate.append(
                    f"{'✅' if disponivel else '❌'} **{hab}**"
                    + (f" — {custo} PE" if custo > 0 else " — passivo")
                )

        if habs_combate:
            embed.add_field(
                name="⚔️ Habilidades Disponíveis",
                value="\n".join(habs_combate),
                inline=False
            )

        # Atributos resumidos
        atributos = ficha.get("atributos", {})
        embed.add_field(
            name="📈 Atributos",
            value=" | ".join(f"**{k[:3]}** {v}" for k, v in atributos.items()),
            inline=False
        )

        embed.set_footer(
            text=f"{FOOTER_TEXT} | ✅ PE suficiente | ❌ PE insuficiente | /atacar para combate")
        await interaction.response.send_message(embed=embed)


async def setup(bot):
    await bot.add_cog(FichaCog(bot))
