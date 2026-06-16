"""
Cog de ficha de personagem — comandos /ficha e /verficha
Fluxo interativo via DM para criação e visualização de fichas
"""
import discord
from discord import app_commands
from discord.ext import commands
import asyncio
import database
from config import COR_EMBED, FOOTER_TEXT

# ─── DADOS DO SISTEMA ─────────────────────────────────────────────────────────

ORIGENS = [
    "Acadêmico", "Artista", "Criminoso", "Cultista", "Executivo",
    "Militar", "Ocultista", "Operário", "Religioso",
    "Servidor Público", "Universitário"
]

CLASSES = ["Combatente", "Especialista", "Ocultista"]

ATRIBUTOS = ["Agilidade", "Força", "Intelecto", "Presença", "Vigor"]

# Perícias disponíveis por classe (escolha 2)
PERICIAS_POR_CLASSE = {
    "Combatente": [
        "Atletismo", "Luta", "Pontaria", "Resistência",
        "Reflexos", "Intimidação", "Sobrevivência", "Táticas"
    ],
    "Especialista": [
        "Furtividade", "Tecnologia", "Medicina", "Enganação",
        "Investigação", "Percepção", "Pilotagem", "Criminologia"
    ],
    "Ocultista": [
        "Ocultismo", "Rituais", "Misticismo", "Intuição",
        "Persuasão", "Lore Paranormal", "Adivinhação", "Canalização"
    ]
}

# Perícias disponíveis por origem (escolha 2)
PERICIAS_POR_ORIGEM = {
    "Acadêmico": [
        "Ciências", "Investigação", "Percepção", "Persuasão",
        "Medicina", "Tecnologia", "Humanidades", "Idiomas"
    ],
    "Artista": [
        "Artes", "Persuasão", "Enganação", "Percepção",
        "Empatia", "Reflexos", "Furtividade", "Humanidades"
    ],
    "Criminoso": [
        "Furtividade", "Enganação", "Criminologia", "Luta",
        "Intimidação", "Pilotagem", "Ladinagem", "Reflexos"
    ],
    "Cultista": [
        "Ocultismo", "Lore Paranormal", "Rituais", "Persuasão",
        "Enganação", "Intuição", "Misticismo", "Humanidades"
    ],
    "Executivo": [
        "Persuasão", "Enganação", "Intimidação", "Finanças",
        "Tecnologia", "Investigação", "Liderança", "Etiqueta"
    ],
    "Militar": [
        "Táticas", "Atletismo", "Pontaria", "Sobrevivência",
        "Resistência", "Luta", "Medicina", "Pilotagem"
    ],
    "Ocultista": [
        "Ocultismo", "Misticismo", "Rituais", "Lore Paranormal",
        "Adivinhação", "Intuição", "Humanidades", "Persuasão"
    ],
    "Operário": [
        "Atletismo", "Resistência", "Ofícios", "Pilotagem",
        "Sobrevivência", "Luta", "Reflexos", "Tecnologia"
    ],
    "Religioso": [
        "Persuasão", "Empatia", "Intuição", "Ocultismo",
        "Humanidades", "Resistência", "Liderança", "Medicina"
    ],
    "Servidor Público": [
        "Investigação", "Percepção", "Persuasão", "Tecnologia",
        "Ciências", "Criminologia", "Humanidades", "Etiqueta"
    ],
    "Universitário": [
        "Ciências", "Investigação", "Tecnologia", "Medicina",
        "Humanidades", "Percepção", "Atletismo", "Idiomas"
    ]
}


def calcular_status(atributos: dict, classe: str) -> dict:
    """Calcula PV, PE e Sanidade com base nos atributos e classe"""
    vigor = atributos.get("Vigor", 1)
    presenca = atributos.get("Presença", 1)
    intelecto = atributos.get("Intelecto", 1)

    pv_base = {"Combatente": 20, "Especialista": 16, "Ocultista": 12}
    pv = pv_base[classe] + (vigor * 4)

    pe_base = {"Combatente": 3, "Especialista": 5, "Ocultista": 8}
    pe = pe_base[classe] + presenca

    san = 12 + (intelecto * 2) + presenca

    return {"pv": pv, "pe": pe, "san": san}


# ─── VIEWS INTERATIVAS ────────────────────────────────────────────────────────

class SeletorOrigem(discord.ui.View):
    def __init__(self, timeout=120):
        super().__init__(timeout=timeout)
        self.escolha = None
        options = [discord.SelectOption(label=o, value=o) for o in ORIGENS]
        select = discord.ui.Select(placeholder="Escolha sua Origem...", options=options)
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
        select = discord.ui.Select(placeholder="Escolha sua Classe...", options=options)
        select.callback = self._callback
        self.add_item(select)

    async def _callback(self, interaction: discord.Interaction):
        self.escolha = interaction.data["values"][0]
        await interaction.response.defer()
        self.stop()


class SeletorPericias(discord.ui.View):
    """Menu de seleção de perícias com quantidade fixa"""
    def __init__(self, pericias_disponiveis: list, quantidade: int, timeout=120):
        super().__init__(timeout=timeout)
        self.escolha = None
        # Limita a 25 opções (limite do Discord Select)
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


# ─── COG ─────────────────────────────────────────────────────────────────────

class FichaCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def _embed_mestre(self, titulo: str, descricao: str) -> discord.Embed:
        embed = discord.Embed(title=titulo, description=descricao, color=COR_EMBED)
        embed.set_footer(text=FOOTER_TEXT)
        return embed

    @app_commands.command(name="ficha", description="Cria ou atualiza sua ficha de personagem de Ordem Paranormal")
    async def ficha(self, interaction: discord.Interaction):
        """Inicia o fluxo interativo de criação de ficha via DM"""
        await interaction.response.send_message(
            "📜 Iniciando criação de ficha... Verifique suas DMs!", ephemeral=True
        )

        dm = await interaction.user.create_dm()

        # Verifica se já existe uma ficha
        ficha_existente = await database.obter_personagem(str(interaction.user.id))
        if ficha_existente:
            embed = self._embed_mestre(
                "⚠️ Ficha Existente",
                f"Você já possui uma ficha para **{ficha_existente['nome']}**.\n"
                "Deseja sobrescrever com uma nova ficha?"
            )
            view = ConfirmacaoView()
            await dm.send(embed=embed, view=view)
            await view.wait()
            if not view.resposta:
                await dm.send(embed=self._embed_mestre(
                    "✅ Operação Cancelada",
                    "Sua ficha atual foi mantida. Use `/verficha` para visualizá-la."
                ))
                return

        def check_dm(m):
            return m.author == interaction.user and isinstance(m.channel, discord.DMChannel)

        # ── Passo 1: Nome ─────────────────────────────────────────────────────
        await dm.send(embed=self._embed_mestre(
            "📝 Criação de Ficha — Passo 1/6",
            "**Qual é o nome do seu personagem?**\nDigite o nome a seguir:"
        ))
        try:
            msg_nome = await self.bot.wait_for("message", check=check_dm, timeout=120)
            nome = msg_nome.content.strip() or "Agente Desconhecido"
        except asyncio.TimeoutError:
            await dm.send("⏰ Tempo esgotado. Use `/ficha` novamente para recomeçar.")
            return

        # ── Passo 2: Origem ───────────────────────────────────────────────────
        view_origem = SeletorOrigem()
        await dm.send(
            embed=self._embed_mestre(
                "📝 Criação de Ficha — Passo 2/6",
                "**Qual é a Origem do seu personagem?**\n"
                "A origem define seu histórico antes de entrar para o Ordo Realitas "
                "e concede **2 perícias treinadas** exclusivas."
            ),
            view=view_origem
        )
        await view_origem.wait()
        if not view_origem.escolha:
            await dm.send("⏰ Tempo esgotado. Use `/ficha` novamente.")
            return
        origem = view_origem.escolha

        # ── Passo 3: Classe ───────────────────────────────────────────────────
        descricao_classes = (
            "**Combatente** — Especializado em combate físico e resistência\n"
            "**Especialista** — Habilidoso em técnicas e conhecimentos práticos\n"
            "**Ocultista** — Domina rituais e poderes paranormais"
        )
        view_classe = SeletorClasse()
        await dm.send(
            embed=self._embed_mestre(
                "📝 Criação de Ficha — Passo 3/6",
                f"**Qual é a Classe do seu personagem?**\n\n{descricao_classes}\n\n"
                "A classe concede **2 perícias treinadas** exclusivas."
            ),
            view=view_classe
        )
        await view_classe.wait()
        if not view_classe.escolha:
            await dm.send("⏰ Tempo esgotado. Use `/ficha` novamente.")
            return
        classe = view_classe.escolha

        # ── Passo 4: Atributos ────────────────────────────────────────────────
        await dm.send(embed=self._embed_mestre(
            "📝 Criação de Ficha — Passo 4/6",
            "**Distribua 15 pontos entre os 5 atributos:**\n\n"
            "• **Agilidade** — Velocidade, esquiva e precisão\n"
            "• **Força** — Poder físico e resistência ao dano\n"
            "• **Intelecto** — Raciocínio, memória e percepção\n"
            "• **Presença** — Carisma, força de vontade e liderança\n"
            "• **Vigor** — Saúde, stamina e pontos de vida\n\n"
            "**Digite os valores separados por vírgula** (na ordem: AGI, FOR, INT, PRE, VIG):\n"
            "Exemplo: `3,2,4,3,3`"
        ))

        atributos = {}
        while True:
            try:
                msg_atrib = await self.bot.wait_for("message", check=check_dm, timeout=120)
                valores = [int(v.strip()) for v in msg_atrib.content.split(",")]
                if len(valores) != 5:
                    await dm.send("❌ Forneça exatamente 5 valores separados por vírgula.")
                    continue
                if any(v < 1 for v in valores):
                    await dm.send("❌ Cada atributo deve ter pelo menos 1 ponto.")
                    continue
                if sum(valores) != 15:
                    await dm.send(f"❌ Os valores somam **{sum(valores)}**. O total deve ser **15**.")
                    continue
                atributos = dict(zip(ATRIBUTOS, valores))
                break
            except ValueError:
                await dm.send("❌ Digite apenas números separados por vírgula. Ex: `3,2,4,3,3`")
            except asyncio.TimeoutError:
                await dm.send("⏰ Tempo esgotado. Use `/ficha` novamente.")
                return

        # ── Passo 5: Perícias da Classe ───────────────────────────────────────
        pericias_classe_pool = PERICIAS_POR_CLASSE[classe]
        view_pericias_classe = SeletorPericias(pericias_classe_pool, 2)
        await dm.send(
            embed=self._embed_mestre(
                "📝 Criação de Ficha — Passo 5/6 — Perícias de Classe",
                f"**Escolha 2 perícias do seu {classe}:**\n\n"
                "Essas perícias refletem o treinamento especializado da sua classe.\n"
                "Perícias treinadas concedem **+5** nos testes relacionados."
            ),
            view=view_pericias_classe
        )
        await view_pericias_classe.wait()
        if not view_pericias_classe.escolha:
            await dm.send("⏰ Tempo esgotado. Use `/ficha` novamente.")
            return
        pericias_classe = view_pericias_classe.escolha

        # ── Passo 6: Perícias da Origem ───────────────────────────────────────
        pericias_origem_pool = PERICIAS_POR_ORIGEM[origem]
        # Remove perícias já selecionadas da classe para evitar duplicatas
        pericias_origem_pool_filtrado = [
            p for p in pericias_origem_pool if p not in pericias_classe
        ]
        # Se sobrou menos de 2 após filtro, usa o pool completo
        if len(pericias_origem_pool_filtrado) < 2:
            pericias_origem_pool_filtrado = pericias_origem_pool

        view_pericias_origem = SeletorPericias(pericias_origem_pool_filtrado, 2)
        await dm.send(
            embed=self._embed_mestre(
                "📝 Criação de Ficha — Passo 6/6 — Perícias de Origem",
                f"**Escolha 2 perícias da sua origem {origem}:**\n\n"
                "Essas perícias refletem sua vida antes do Ordo Realitas.\n"
                "Você terá **4 perícias treinadas** no total."
            ),
            view=view_pericias_origem
        )
        await view_pericias_origem.wait()
        if not view_pericias_origem.escolha:
            await dm.send("⏰ Tempo esgotado. Use `/ficha` novamente.")
            return
        pericias_origem = view_pericias_origem.escolha

        # Une as perícias sem duplicatas
        todas_pericias = list(dict.fromkeys(pericias_classe + pericias_origem))

        # ── Cálculo de Status ─────────────────────────────────────────────────
        status = calcular_status(atributos, classe)

        dados_ficha = {
            "nome": nome,
            "origem": origem,
            "classe": classe,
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

        # ── Confirmação Final ─────────────────────────────────────────────────
        embed_confirmacao = discord.Embed(
            title=f"📋 Ficha de {nome} — Revisão Final",
            description="Confirme os dados antes de salvar:",
            color=COR_EMBED
        )
        embed_confirmacao.add_field(name="🎭 Origem", value=origem, inline=True)
        embed_confirmacao.add_field(name="⚔️ Classe", value=classe, inline=True)
        embed_confirmacao.add_field(name="🔮 NEX", value="5%", inline=True)

        embed_confirmacao.add_field(
            name="📊 Atributos",
            value="\n".join(f"**{k}:** {v}" for k, v in atributos.items()),
            inline=True
        )
        embed_confirmacao.add_field(
            name="💪 Status Calculado",
            value=(
                f"❤️ PV: **{status['pv']}**\n"
                f"🔵 PE: **{status['pe']}**\n"
                f"🧠 SAN: **{status['san']}**"
            ),
            inline=True
        )
        embed_confirmacao.add_field(
            name=f"🎯 Perícias Treinadas ({len(todas_pericias)})",
            value=(
                f"**Da Classe ({classe}):** {', '.join(pericias_classe)}\n"
                f"**Da Origem ({origem}):** {', '.join(pericias_origem)}"
            ),
            inline=False
        )
        embed_confirmacao.set_footer(text=FOOTER_TEXT)

        view_salvar = ConfirmacaoView()
        await dm.send(embed=embed_confirmacao, view=view_salvar)
        await view_salvar.wait()

        if view_salvar.resposta:
            await database.salvar_personagem(str(interaction.user.id), dados_ficha)
            await dm.send(embed=self._embed_mestre(
                "✅ Ficha Salva com Sucesso!",
                f"**{nome}** está pronto para enfrentar o paranormal.\n"
                "Use `/aventura` para iniciar sua jornada ou `/verficha` para consultar sua ficha."
            ))
        else:
            await dm.send(embed=self._embed_mestre(
                "❌ Ficha Descartada",
                "A criação foi cancelada. Use `/ficha` para tentar novamente."
            ))

    @app_commands.command(name="verficha", description="Exibe sua ficha de personagem atual")
    async def verficha(self, interaction: discord.Interaction):
        """Exibe a ficha do personagem em um embed formatado"""
        ficha = await database.obter_personagem(str(interaction.user.id))

        if not ficha:
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="❌ Sem Ficha",
                    description="Você não possui uma ficha de personagem.\nUse `/ficha` para criar uma!",
                    color=COR_EMBED
                ).set_footer(text=FOOTER_TEXT),
                ephemeral=True
            )
            return

        pv_bar = _barra(ficha["pv_atual"], ficha["pv_max"])
        pe_bar = _barra(ficha["pe_atual"], ficha["pe_max"])
        san_bar = _barra(ficha["san_atual"], ficha["san_max"])

        embed = discord.Embed(
            title=f"📋 Ficha de {ficha['nome']}",
            color=COR_EMBED
        )
        embed.set_thumbnail(url=interaction.user.display_avatar.url)
        embed.add_field(name="🎭 Origem", value=ficha["origem"], inline=True)
        embed.add_field(name="⚔️ Classe", value=ficha["classe"], inline=True)
        embed.add_field(name="🔮 NEX", value=f"{ficha['nex']}%", inline=True)

        embed.add_field(
            name="📊 Atributos",
            value="\n".join(f"**{k}:** {v}" for k, v in ficha["atributos"].items()),
            inline=True
        )
        embed.add_field(
            name="💪 Status",
            value=(
                f"❤️ `{pv_bar}` {ficha['pv_atual']}/{ficha['pv_max']}\n"
                f"🔵 `{pe_bar}` {ficha['pe_atual']}/{ficha['pe_max']}\n"
                f"🧠 `{san_bar}` {ficha['san_atual']}/{ficha['san_max']}"
            ),
            inline=True
        )

        # Exibe perícias agrupadas por origem e classe
        pericias = ficha.get("pericias", [])
        if pericias:
            embed.add_field(
                name=f"🎯 Perícias Treinadas ({len(pericias)})",
                value=", ".join(f"**{p}**" for p in pericias),
                inline=False
            )
        else:
            embed.add_field(
                name="🎯 Perícias Treinadas",
                value="*Nenhuma perícia registrada*",
                inline=False
            )

        if ficha.get("habilidades"):
            embed.add_field(
                name="✨ Habilidades",
                value=", ".join(ficha["habilidades"]),
                inline=False
            )

        if ficha.get("inventario"):
            embed.add_field(
                name="🎒 Inventário",
                value=", ".join(ficha["inventario"]),
                inline=False
            )

        embed.set_footer(text=FOOTER_TEXT)
        await interaction.response.send_message(embed=embed)


def _barra(atual: int, maximo: int, tamanho: int = 8) -> str:
    """Gera uma barra visual de progresso"""
    cheio = int((atual / maximo) * tamanho) if maximo > 0 else 0
    return "█" * cheio + "░" * (tamanho - cheio)


async def setup(bot):
    await bot.add_cog(FichaCog(bot))
