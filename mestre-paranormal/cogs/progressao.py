"""
Cog de progressão — sistema de avanço de NEX com ganhos de status e habilidades
Comandos: /subir_nex, /habilidades
"""
import discord
from discord import app_commands
from discord.ext import commands
import database
from config import COR_EMBED, FOOTER_TEXT

# ─── SEQUÊNCIA DE NEX ─────────────────────────────────────────────────────────
# Em Ordem Paranormal o NEX cresce em passos de 5% até 95%, depois vai a 99%
SEQUENCIA_NEX = [5, 10, 15, 20, 25, 30, 35, 40,
                 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 99]

# ─── GANHOS DE STATUS POR NÍVEL (por classe) ──────────────────────────────────
# Cada subida de NEX (5 pontos) concede:
GANHOS_POR_CLASSE = {
    #              PV   PE   SAN
    "Combatente": (4,   0,   1),
    "Especialista": (3,   1,   1),
    "Ocultista":  (2,   2,   1),
}

# ─── HABILIDADES ESPECIAIS POR MARCO (NEX → classe → habilidade) ──────────────
# Marcos em: 10, 20, 30, 50, 75, 99
HABILIDADES_MARCO: dict[int, dict[str, tuple[str, str]]] = {
    10: {
        "Combatente":  (
            "Golpe Brutal",
            "Uma vez por cena, um ataque corpo a corpo causa **+1d8** de dano extra."
        ),
        "Especialista": (
            "Análise Tática",
            "Recebe **+3** em todos os testes de Investigação e Percepção."
        ),
        "Ocultista":   (
            "Canal Aprimorado",
            "Rituais e habilidades custam **–1 PE** (mínimo 1)."
        ),
    },
    20: {
        "Combatente":  (
            "Pele de Ferro",
            "Reduz **3 pontos** de qualquer dano recebido por turno."
        ),
        "Especialista": (
            "Versatilidade",
            "Pode usar qualquer perícia não treinada sem a penalidade de –5."
        ),
        "Ocultista":   (
            "Escudo Astral",
            "Absorve até **5 de dano paranormal** por cena (gasta 1 PE para ativar)."
        ),
    },
    30: {
        "Combatente":  (
            "Fúria de Combate",
            "Pode realizar **dois ataques no mesmo turno** com –2 no acerto de cada um."
        ),
        "Especialista": (
            "Oportunidade",
            "Sempre que um inimigo errar um ataque, pode fazer um **contra-ataque imediato** grátis."
        ),
        "Ocultista":   (
            "Olhar do Além",
            "Detecta automaticamente entidades paranormais e rituais ocultos num raio de 30m."
        ),
    },
    50: {
        "Combatente":  (
            "Presença Intimidante",
            "Enquanto estiver em combate, inimigos sofrem **–2 em ataques** contra seus aliados."
        ),
        "Especialista": (
            "Especialização Extrema",
            "Escolha 1 perícia treinada: o bônus dela **dobra** em todos os testes."
        ),
        "Ocultista":   (
            "Nexo Paranormal",
            "Em locais com atividade paranormal, a CD de rituais é reduzida em **3**."
        ),
    },
    75: {
        "Combatente":  (
            "Veterano do Ordo",
            "PV máximo aumenta **+10** adicionalmente e o personagem é imune a efeitos de medo."
        ),
        "Especialista": (
            "Fantasma",
            "Gasta **2 PE** para ser ignorado por inimigos por 1 turno completo."
        ),
        "Ocultista":   (
            "Forma Etérea",
            "Gasta **3 PE** para existir parcialmente no Outro Lado — imune a ataques físicos por 1 turno."
        ),
    },
    99: {
        "Combatente":  (
            "Campeão do Ordo Realitas",
            "Acerta crítico com **18–20** (natural); dano crítico **triplica** os dados."
        ),
        "Especialista": (
            "Lenda Viva",
            "Nunca rola menos que **5** em qualquer teste; relança automaticamente resultados de 1 e 2."
        ),
        "Ocultista":   (
            "Mestre do Outro Lado",
            "PE máximo **dobra**; pode lançar **1 ritual por cena** sem custo de PE."
        ),
    },
}

# ─── TÍTULOS POR FAIXA DE NEX ────────────────────────────────────────────────


def _titulo_nex(nex: int) -> str:
    if nex < 15:
        return "Recruta"
    if nex < 25:
        return "Iniciado"
    if nex < 35:
        return "Agente"
    if nex < 50:
        return "Veterano"
    if nex < 65:
        return "Especialista do Ordo"
    if nex < 80:
        return "Agente Sênior"
    if nex < 99:
        return "Mestre de Campo"
    return "Lenda do Ordo Realitas"


def _proximo_nex(nex_atual: int) -> int | None:
    """Retorna o próximo NEX da sequência, ou None se já estiver no máximo."""
    for n in SEQUENCIA_NEX:
        if n > nex_atual:
            return n
    return None


def _barra_nex(nex: int) -> str:
    """Barra de progresso visual de NEX (de 5% a 99%)"""
    pct = (nex - 5) / (99 - 5)
    cheio = round(pct * 20)
    return "▰" * cheio + "▱" * (20 - cheio)


# ─── COG ─────────────────────────────────────────────────────────────────────

class ProgressaoCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # ── /subir_nex ────────────────────────────────────────────────────────────

    @app_commands.command(
        name="subir_nex",
        description="Aumenta o NEX do personagem, desbloqueando habilidades e aumentando status"
    )
    async def subir_nex(self, interaction: discord.Interaction):
        """Fluxo interativo de progressão de NEX com confirmação"""
        ficha = await database.obter_personagem(str(interaction.user.id))

        if not ficha:
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="❌ Sem Ficha",
                    description="Use `/ficha` para criar seu personagem primeiro.",
                    color=0x8B0000
                ).set_footer(text=FOOTER_TEXT),
                ephemeral=True
            )
            return

        nex_atual = ficha["nex"]
        nex_novo = _proximo_nex(nex_atual)

        if nex_novo is None:
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="🏆 NEX Máximo Atingido!",
                    description=(
                        f"**{ficha['nome']}** já alcançou o **NEX 99%** — "
                        f"o ápice do contato com o Outro Lado.\n\n"
                        f"*Nenhum agente do Ordo Realitas chegou mais longe.*"
                    ),
                    color=0xFFD700
                ).set_footer(text=FOOTER_TEXT),
                ephemeral=True
            )
            return

        classe = ficha["classe"]
        pv_g, pe_g, san_g = GANHOS_POR_CLASSE[classe]

        # Verifica se nex_novo é um marco com habilidade
        marco = HABILIDADES_MARCO.get(nex_novo, {})
        hab_info = marco.get(classe)  # (nome, descricao) ou None

        titulo_antes = _titulo_nex(nex_atual)
        titulo_depois = _titulo_nex(nex_novo)
        mudou_titulo = titulo_antes != titulo_depois

        # ── Embed de Preview ─────────────────────────────────────────────────
        embed_preview = discord.Embed(
            title=f"🔮 Progressão de NEX — {ficha['nome']}",
            description=(
                f"Você está prestes a avançar de **NEX {nex_atual}%** para **NEX {nex_novo}%**.\n"
                f"Confirme para aplicar os ganhos abaixo."
            ),
            color=0x9B59B6
        )

        embed_preview.add_field(
            name="📊 Ganhos de Status",
            value=(
                f"❤️ PV: {ficha['pv_max']} → **{ficha['pv_max'] + pv_g}** (+{pv_g})\n"
                f"🔵 PE: {ficha['pe_max']} → **{ficha['pe_max'] + pe_g}** (+{pe_g})\n"
                f"🧠 SAN: {ficha['san_max']} → **{ficha['san_max'] + san_g}** (+{san_g})"
            ),
            inline=True
        )

        embed_preview.add_field(
            name="🔮 NEX",
            value=(
                f"`{_barra_nex(nex_atual)}`\n"
                f"**{nex_atual}% → {nex_novo}%**\n"
                f"*{_titulo_nex(nex_novo)}*"
            ),
            inline=True
        )

        if mudou_titulo:
            embed_preview.add_field(
                name="🎖️ Novo Título",
                value=f"~~{titulo_antes}~~ → **{titulo_depois}**",
                inline=False
            )

        if hab_info:
            nome_hab, desc_hab = hab_info
            embed_preview.add_field(
                name=f"✨ Habilidade Desbloqueada — {nome_hab}",
                value=desc_hab,
                inline=False
            )

        proximo_marco = next(
            (nex for nex in sorted(HABILIDADES_MARCO.keys()) if nex > nex_novo), None
        )
        if proximo_marco and not hab_info:
            embed_preview.add_field(
                name="📍 Próximo Marco",
                value=f"Habilidade especial ao atingir **NEX {proximo_marco}%**",
                inline=False
            )

        embed_preview.set_footer(text=FOOTER_TEXT)

        # ── Botões de confirmação ─────────────────────────────────────────────
        view = _ConfirmacaoNex(
            ficha=ficha,
            nex_novo=nex_novo,
            pv_g=pv_g,
            pe_g=pe_g,
            san_g=san_g,
            hab_nova=hab_info[0] if hab_info else None,
            embed_preview=embed_preview,
        )
        await interaction.response.send_message(embed=embed_preview, view=view)

    # ── /habilidades ──────────────────────────────────────────────────────────

    @app_commands.command(
        name="habilidades",
        description="Lista todas as habilidades do seu personagem e as próximas a desbloquear"
    )
    async def habilidades(self, interaction: discord.Interaction):
        """Exibe habilidades atuais e roadmap de desbloqueios futuros"""
        ficha = await database.obter_personagem(str(interaction.user.id))

        if not ficha:
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="❌ Sem Ficha",
                    description="Use `/ficha` para criar seu personagem primeiro.",
                    color=0x8B0000
                ).set_footer(text=FOOTER_TEXT),
                ephemeral=True
            )
            return

        nex = ficha["nex"]
        classe = ficha["classe"]
        habs_atuais = ficha.get("habilidades", [])

        embed = discord.Embed(
            title=f"✨ Habilidades de {ficha['nome']}",
            color=COR_EMBED
        )
        embed.set_thumbnail(url=interaction.user.display_avatar.url)
        embed.add_field(
            name="🔮 NEX Atual",
            value=(
                f"`{_barra_nex(nex)}`\n"
                f"**{nex}%** — *{_titulo_nex(nex)}*"
            ),
            inline=False
        )

        # Habilidades já desbloqueadas
        if habs_atuais:
            linhas_hab = []
            for hab in habs_atuais:
                # Busca descrição no mapa de marcos
                desc = None
                for marco_nex, classe_map in HABILIDADES_MARCO.items():
                    info = classe_map.get(classe)
                    if info and info[0] == hab:
                        desc = info[1]
                        break
                if desc:
                    linhas_hab.append(f"**{hab}**\n↳ {desc}")
                else:
                    linhas_hab.append(f"**{hab}**")
            embed.add_field(
                name=f"✅ Desbloqueadas ({len(habs_atuais)})",
                value="\n\n".join(linhas_hab),
                inline=False
            )
        else:
            embed.add_field(
                name="✅ Desbloqueadas",
                value=(
                    "*Nenhuma habilidade especial ainda.*\n"
                    f"Próxima habilidade ao atingir **NEX 10%** com `/subir_nex`."
                ),
                inline=False
            )

        # Habilidades futuras (próximos 3 marcos)
        marcos_futuros = [
            (n, HABILIDADES_MARCO[n][classe])
            for n in sorted(HABILIDADES_MARCO.keys())
            if n > nex and classe in HABILIDADES_MARCO[n]
        ][:3]

        if marcos_futuros:
            linhas_futuras = []
            for marco_nex, (nome_h, desc_h) in marcos_futuros:
                linhas_futuras.append(
                    f"🔒 **NEX {marco_nex}%** — {nome_h}\n↳ *{desc_h}*"
                )
            embed.add_field(
                name="🔒 Próximas Habilidades",
                value="\n\n".join(linhas_futuras),
                inline=False
            )
        elif nex == 99:
            embed.add_field(
                name="🏆 Habilidades Completas",
                value="Você desbloqueou todas as habilidades possíveis para sua classe!",
                inline=False
            )

        embed.set_footer(
            text=f"{FOOTER_TEXT} | /subir_nex para avançar"
        )
        await interaction.response.send_message(embed=embed)


# ─── VIEW DE CONFIRMAÇÃO ─────────────────────────────────────────────────────

class _ConfirmacaoNex(discord.ui.View):
    def __init__(
        self, ficha, nex_novo, pv_g, pe_g, san_g, hab_nova, embed_preview
    ):
        super().__init__(timeout=60)
        self.ficha = ficha
        self.nex_novo = nex_novo
        self.pv_g = pv_g
        self.pe_g = pe_g
        self.san_g = san_g
        self.hab_nova = hab_nova
        self.embed_preview = embed_preview
        self.usada = False

    @discord.ui.button(label="✅ Confirmar Progressão", style=discord.ButtonStyle.success)
    async def confirmar(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.usada:
            return
        self.usada = True
        self.stop()

        ganhos = {
            "nex_novo":      self.nex_novo,
            "pv_ganho":      self.pv_g,
            "pe_ganho":      self.pe_g,
            "san_ganho":     self.san_g,
            "habilidade_nova": self.hab_nova,
        }

        ok = await database.subir_nex_personagem(
            str(interaction.user.id), ganhos
        )

        if not ok:
            await interaction.response.send_message(
                "❌ Erro ao aplicar progressão. Tente novamente.", ephemeral=True
            )
            return

        ficha = self.ficha
        nex_novo = self.nex_novo

        # Embed de confirmação
        embed_ok = discord.Embed(
            title=f"🎉 NEX {nex_novo}% Alcançado!",
            description=(
                f"**{ficha['nome']}** avançou para **NEX {nex_novo}%** — "
                f"*{_titulo_nex(nex_novo)}*.\n\n"
                f"Os ganhos foram aplicados à sua ficha."
            ),
            color=0x27AE60
        )
        embed_ok.add_field(
            name="📊 Novos Máximos",
            value=(
                f"❤️ PV: **{ficha['pv_max'] + self.pv_g}** (+{self.pv_g})\n"
                f"🔵 PE: **{ficha['pe_max'] + self.pe_g}** (+{self.pe_g})\n"
                f"🧠 SAN: **{ficha['san_max'] + self.san_g}** (+{self.san_g})"
            ),
            inline=True
        )
        embed_ok.add_field(
            name="🔮 Progressão",
            value=f"`{_barra_nex(nex_novo)}`\n**{nex_novo}%**",
            inline=True
        )

        if self.hab_nova:
            marco_info = HABILIDADES_MARCO.get(
                nex_novo, {}).get(ficha["classe"])
            desc_hab = marco_info[1] if marco_info else ""
            embed_ok.add_field(
                name=f"✨ Habilidade Desbloqueada!",
                value=f"**{self.hab_nova}**\n{desc_hab}",
                inline=False
            )

        proximo = _proximo_nex(nex_novo)
        if proximo:
            p_g, pe_g2, s_g = GANHOS_POR_CLASSE[ficha["classe"]]
            embed_ok.add_field(
                name=f"📍 Próxima Progressão — NEX {proximo}%",
                value=(
                    f"+{p_g} PV • +{pe_g2} PE • +{s_g} SAN"
                    + (
                        f"\n✨ Habilidade especial!"
                        if proximo in HABILIDADES_MARCO
                        else ""
                    )
                ),
                inline=False
            )
        else:
            embed_ok.add_field(
                name="🏆 NEX Máximo Atingido!",
                value="Você alcançou o pico do Ordo Realitas. Nenhum agente chegou mais longe.",
                inline=False
            )

        embed_ok.set_footer(text=FOOTER_TEXT)

        # Desativa o botão original
        for item in self.children:
            item.disabled = True
        await interaction.message.edit(view=self)
        await interaction.response.send_message(embed=embed_ok)

    @discord.ui.button(label="❌ Cancelar", style=discord.ButtonStyle.secondary)
    async def cancelar(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.usada:
            return
        self.usada = True
        self.stop()

        for item in self.children:
            item.disabled = True
        await interaction.message.edit(view=self)
        await interaction.response.send_message(
            embed=discord.Embed(
                title="❌ Progressão Cancelada",
                description="Nenhuma alteração foi feita na ficha.",
                color=0x888888
            ).set_footer(text=FOOTER_TEXT),
            ephemeral=True
        )

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


async def setup(bot):
    await bot.add_cog(ProgressaoCog(bot))
