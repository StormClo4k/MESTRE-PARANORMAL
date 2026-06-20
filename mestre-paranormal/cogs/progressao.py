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

# ─── TRILHAS DE COMBATENTE ───────────────────────────────────────────────────
# Combatentes escolhem uma trilha no NEX 10% e ganham 4 habilidades (NEX 10%, 40%, 65%, 99%)
TRILHAS_COMBATENTE: dict[str, dict[int, tuple[str, str]]] = {
    "Aniquilador": {
        10: (
            "A Favorita",
            "Escolha uma arma para ser sua favorita (ex: katana ou fuzil de assalto). A categoria da arma escolhida é reduzida em I."
        ),
        40: (
            "Técnica Secreta",
            "A categoria da arma favorita passa a ser reduzida em II. Quando faz um ataque com ela, você pode gastar **2 PE** para executar um dos efeitos (Amplo ou Destruidor) como parte do ataque. Você pode adicionar mais efeitos gastando **+2 PE** por efeito adicional."
        ),
        65: (
            "Técnica Sublime",
            "Você adiciona novos efeitos à sua Técnica Secreta: **Letal** (aumenta margem de ameaça em +2) e **Perfurante** (ignora até 5 pontos de resistência a dano)."
        ),
        99: (
            "Máquina de Matar",
            "A categoria da arma favorita passa a ser reduzida em III, ela recebe +2 na margem de ameaça e seu dano aumenta em um dado do mesmo tipo."
        ),
    },
    "Comandante de Campo": {
        10: (
            "Inspirar Confiança",
            "Sua liderança inspira seus aliados. Você pode gastar uma reação e **2 PE** para fazer um aliado em alcance curto rolar novamente um teste recém realizado."
        ),
        40: (
            "Estrategista",
            "Você pode direcionar aliados em alcance curto. Gaste uma ação padrão e **1 PE** por aliado que quiser direcionar (limitado pelo seu Intelecto). No próximo turno dos aliados afetados, eles ganham uma ação de movimento adicional."
        ),
        65: (
            "Brecha na Guarda",
            "Uma vez por rodada, quando um aliado causar dano em um inimigo que esteja em seu alcance curto, você pode gastar uma reação e **2 PE** para que você ou outro aliado em alcance curto faça um ataque adicional. O alcance de suas habilidades aumenta para médio."
        ),
        99: (
            "Oficial Comandante",
            "Você pode gastar uma ação padrão e **5 PE** para que cada aliado que você possa ver em alcance médio receba uma ação padrão adicional no próximo turno dele."
        ),
    },
    "Guerreiro": {
        10: (
            "Técnica Letal",
            "Você recebe um aumento de +2 na margem de ameaça com todos os seus ataques corpo a corpo."
        ),
        40: (
            "Revidar",
            "Sempre que bloquear um ataque, você pode gastar uma reação e **2 PE** para fazer um ataque corpo a corpo no inimigo que o atacou."
        ),
        65: (
            "Força Opressora",
            "Quando acerta um ataque corpo a corpo, você pode gastar **1 PE** para realizar uma manobra derrubar ou empurrar contra o alvo. Se escolher *empurrar*, recebe um bônus de +5 para cada 10 pontos de dano que causou. Se escolher *derrubar* e vencer, você pode gastar **1 PE** para fazer um ataque adicional."
        ),
        99: (
            "Potência Máxima",
            "Quando usa seu *Ataque Especial* com armas corpo a corpo, todos os bônus numéricos são dobrados."
        ),
    },
    "Operações Especiais": {
        10: (
            "Iniciativa Aprimorada",
            "Você recebe +5 em Iniciativa e uma ação de movimento adicional na primeira rodada."
        ),
        40: (
            "Ataque Extra",
            "Uma vez por rodada, quando faz um ataque, você pode gastar **2 PE** para fazer um ataque adicional."
        ),
        65: (
            "Surto de Adrenalina",
            "Uma vez por rodada, você pode gastar **5 PE** para realizar uma ação padrão ou de movimento adicional."
        ),
        99: (
            "Sempre Alerta",
            "Você recebe uma ação padrão adicional no início de cada cena de combate."
        ),
    },
    "Tropa de Choque": {
        10: (
            "Casca Grossa",
            "Você recebe +1 PV para cada 5% de NEX e, quando faz um bloqueio, soma seu Vigor na resistência a dano recebida."
        ),
        40: (
            "Cai Dentro",
            "Sempre que um oponente em alcance curto ataca um de seus aliados, você pode gastar uma reação e **1 PE** para fazer com que esse oponente faça um teste de Vontade (DT Vig). Se falhar, o oponente deve atacar você em vez de seu aliado."
        ),
        65: (
            "Duro de Matar",
            "Ao sofrer dano não paranormal, você pode gastar uma reação e **2 PE** para reduzir esse dano à metade. Em NEX 85%, você pode usar esta habilidade para reduzir dano paranormal também."
        ),
        99: (
            "Inquebrável",
            "Enquanto estiver machucado, você recebe +5 na Defesa e resistência a dano 5. Enquanto estiver morrendo, você não fica indefeso e ainda pode realizar ações normalmente."
        ),
    },
}

# ─── PODERES DE COMBATENTE ───────────────────────────────────────────────────
# Combatentes ganham um poder a cada 15% de NEX (15, 30, 45, 60, 75, 90)
# Podem escolher entre 3 opções disponíveis
PODERES_COMBATENTE: dict[str, str] = {
    "Ataque Especial": (
        "Quando faz um ataque, você pode gastar 2 PE para receber +5 no teste de ataque ou +10 na rolagem de dano. "
        "Conforme avança de NEX, o bônus aumenta: **NEX 35%** (+1d8), **NEX 55%** (+4 PE, +15), **NEX 85%** (+5 PE, +20)."
    ),
    "Armamento Pesado": (
        "Você recebe proficiência com armas pesadas. Pré-requisito: Força 2. "
        "Permite usar armas como espadas grandes e outros armamentos pesados sem penalidade."
    ),
    "Ataque Marcial": (
        "Seus ataques corpo a corpo causam **+1d6** de dano extra. "
        "Com NEX 35%: **+1d8**. Com NEX 70%: **+1d10**."
    ),
    "Ataque de Oportunidade": (
        "Gastar uma ação e 1 PE para fazer um ataque corpo a corpo contra inimigos próximos como reação."
    ),
    "Combater com Duas Armas": (
        "Você pode empunhar duas armas (uma em cada mão) e fazer uma ação adicional para atacar com a segunda arma."
    ),
    "Combate Defensivo": (
        "Quando você está sendo atacado violentamente, gastar uma ação e até 5 PE para receber +5 na Defesa até seu próximo turno."
    ),
    "Golpe Demolidor": (
        "Gastar 1 PE para adicionar +1d6 ao dano de um ataque e possibilitar quebra de objetos ou estruturas."
    ),
    "Golpe Pesado": (
        "Seus ataques corpo a corpo aumentam +1 ponto de dano por nível de NEX (progressão escalonada)."
    ),
    "Incansável": (
        "Gastar 2 PE para fazer uma ação de investigação ou movimento adicional num turno de combate."
    ),
    "Proteção Pesada": (
        "Você recebe proficiência com proteções pesadas. Pré-requisito: NEX 30%. "
        "Permite usar armaduras pesadas com menor penalidade de mobilidade."
    ),
    "Reflexos Defensivos": (
        "Você recebe **+2** em sua Defesa permanentemente. Pré-requisito: Agilidade 2."
    ),
    "Saque Rápido": (
        "Sacar ou guardar itens (armas, ferramentas) conta como ação livre, não como ação principal."
    ),
    "Seguro e Gatilho": (
        "Após fazer um ataque com uma arma de fogo, você pode fazer outro ataque com a mesma arma como ação bônus."
    ),
}

# Poderes disponíveis para cada NEX de combatente
# A cada 15% de NEX, o combatente ganha um poder e escolhe entre 3 opções
PODERES_POR_NEX_COMBATENTE = {
    15: ["Ataque Especial", "Ataque Marcial", "Reflexos Defensivos"],
    30: ["Armamento Pesado", "Ataque de Oportunidade", "Saque Rápido"],
    45: ["Combater com Duas Armas", "Incansável", "Combate Defensivo"],
    60: ["Golpe Demolidor", "Golpe Pesado", "Proteção Pesada"],
    75: ["Seguro e Gatilho", "Ataque de Oportunidade", "Reflexos Defensivos"],
    90: ["Golpe Pesado", "Combate Defensivo", "Ataque Especial"],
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

        # Verifica se é ganho de poder/trilha para Combatente
        trilha_novo = False
        trilha_habilidade = False
        poder_novo = None

        if classe == "Combatente":
            # NEX 10% - oferecer trilha
            if nex_novo == 10:
                trilha_novo = True
            # NEX 40%, 65%, 99% - oferecer habilidade da trilha escolhida
            elif nex_novo in [40, 65, 99] and ficha.get("trilha"):
                trilha_habilidade = True
            # Outros NEX com poderes genéricos
            elif nex_novo in PODERES_POR_NEX_COMBATENTE:
                poder_novo = True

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

        if trilha_novo:
            embed_preview.add_field(
                name="🗡️ Escolha sua Trilha de Combatente",
                value="Você pode escolher uma das 5 trilhas ao confirmar a progressão! Cada trilha oferece habilidades únicas.",
                inline=False
            )

        if trilha_habilidade:
            trilha = ficha.get("trilha", "")
            if trilha in TRILHAS_COMBATENTE and nex_novo in TRILHAS_COMBATENTE[trilha]:
                nome_hab, desc_hab = TRILHAS_COMBATENTE[trilha][nex_novo]
                embed_preview.add_field(
                    name=f"✨ Habilidade de Trilha — {nome_hab}",
                    value=desc_hab,
                    inline=False
                )

        if poder_novo:
            embed_preview.add_field(
                name="⚔️ Novo Poder de Combatente",
                value="Você pode escolher um novo poder de combatente ao confirmar a progressão!",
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
            trilha_novo=trilha_novo,
            trilha_habilidade=trilha_habilidade,
            poder_novo=poder_novo,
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

        # Trilha do Combatente (se aplicável)
        if classe == "Combatente":
            trilha = ficha.get("trilha", "")
            if trilha:
                embed.add_field(
                    name="🗡️ Trilha de Combatente",
                    value=f"**{trilha}**",
                    inline=False
                )
            else:
                embed.add_field(
                    name="🗡️ Trilha de Combatente",
                    value="*Nenhuma trilha escolhida ainda.*\nEscolha uma ao atingir **NEX 10%**.",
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
                # Se não encontrou em marcos, procura nas trilhas
                if not desc and classe == "Combatente" and trilha:
                    trilha_obj = TRILHAS_COMBATENTE.get(trilha, {})
                    for hab_nex, (nome_hab, desc_hab) in trilha_obj.items():
                        if nome_hab == hab:
                            desc = desc_hab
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

        # Poderes de Combatente (se aplicável)
        if classe == "Combatente":
            trilha = ficha.get("trilha", "")
            
            # Se tem uma trilha, mostrar próximas habilidades da trilha
            if trilha and trilha in TRILHAS_COMBATENTE:
                trilha_habs = TRILHAS_COMBATENTE[trilha]
                proximos_trilha_nex = [
                    n for n in sorted(trilha_habs.keys())
                    if n > nex
                ][:3]

                if proximos_trilha_nex:
                    linhas_prox_trilha = []
                    for trilha_nex in proximos_trilha_nex:
                        nome_hab, desc_hab = trilha_habs[trilha_nex]
                        linhas_prox_trilha.append(
                            f"🔒 **NEX {trilha_nex}%** — {nome_hab}\n↳ *{desc_hab[:100]}...*"
                        )
                    embed.add_field(
                        name="🗡️ Próximas Habilidades de Trilha",
                        value="\n\n".join(linhas_prox_trilha),
                        inline=False
                    )
            
            poderes = ficha.get("poderes", [])
            if poderes:
                linhas_poderes = []
                for poder in poderes:
                    desc = PODERES_COMBATENTE.get(
                        poder, "Descrição não disponível")
                    linhas_poderes.append(f"**{poder}**\n↳ {desc[:150]}...")
                embed.add_field(
                    name=f"⚔️ Poderes de Combatente ({len(poderes)})",
                    value="\n\n".join(linhas_poderes),
                    inline=False
                )
            else:
                embed.add_field(
                    name="⚔️ Poderes de Combatente",
                    value="*Nenhum poder desbloqueado ainda.*\nGanhe um novo poder ao atingir **NEX 15%**!",
                    inline=False
                )

            # Próximos poderes para combatentes
            proximos_poderes_nex = [
                n for n in sorted(PODERES_POR_NEX_COMBATENTE.keys())
                if n > nex
            ][:3]

            if proximos_poderes_nex:
                linhas_prox_poderes = []
                for poder_nex in proximos_poderes_nex:
                    poderes_opcao = PODERES_POR_NEX_COMBATENTE[poder_nex]
                    linhas_prox_poderes.append(
                        f"🔒 **NEX {poder_nex}%** — Escolha entre:\n"
                        + ", ".join(poderes_opcao[:2]) + "..."
                    )
                embed.add_field(
                    name="🔓 Próximos Poderes",
                    value="\n\n".join(linhas_prox_poderes),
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
        self, ficha, nex_novo, pv_g, pe_g, san_g, hab_nova, trilha_novo, trilha_habilidade, poder_novo, embed_preview
    ):
        super().__init__(timeout=60)
        self.ficha = ficha
        self.nex_novo = nex_novo
        self.pv_g = pv_g
        self.pe_g = pe_g
        self.san_g = san_g
        self.hab_nova = hab_nova
        self.trilha_novo = trilha_novo
        self.trilha_habilidade = trilha_habilidade
        self.poder_novo = poder_novo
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

        # Se é combatente e ganhou uma trilha, oferecer seleção de trilha
        if self.trilha_novo:
            embed_trilha = discord.Embed(
                title="🗡️ Escolha sua Trilha de Combatente",
                description=f"**{ficha['nome']}**, você atingiu o NEX 10%! Escolha uma das 5 trilhas para especializar seu estilo de combate:\n\nCada trilha oferece 4 habilidades progressivas (NEX 10%, 40%, 65%, 99%).",
                color=0xFF9500
            )

            for trilha_nome, habs in TRILHAS_COMBATENTE.items():
                hab_10 = habs.get(10)
                if hab_10:
                    desc = hab_10[1][:150] + "..." if len(hab_10[1]) > 150 else hab_10[1]
                    trilha_emoji = {
                        "Aniquilador": "⚔️",
                        "Comandante de Campo": "🎖️",
                        "Guerreiro": "💪",
                        "Operações Especiais": "🎯",
                        "Tropa de Choque": "🛡️",
                    }.get(trilha_nome, "🗡️")
                    embed_trilha.add_field(
                        name=f"{trilha_emoji} {trilha_nome}",
                        value=f"**{hab_10[0]}**\n{desc}",
                        inline=False
                    )

            embed_trilha.set_footer(text=FOOTER_TEXT)

            view_trilha = _SelecionarTrilha(
                user_id=str(interaction.user.id),
                trilhas=list(TRILHAS_COMBATENTE.keys()),
            )
            await interaction.followup.send(embed=embed_trilha, view=view_trilha)

        # Se é combatente e ganhou habilidade de trilha, adicionar automaticamente
        elif self.trilha_habilidade:
            trilha = ficha.get("trilha", "")
            if trilha in TRILHAS_COMBATENTE and self.nex_novo in TRILHAS_COMBATENTE[trilha]:
                hab_nome, hab_desc = TRILHAS_COMBATENTE[trilha][self.nex_novo]
                # Adicionar a habilidade de trilha à lista de habilidades
                ok_add = await database.adicionar_habilidade(str(interaction.user.id), hab_nome)
                if ok_add:
                    embed_trilha_add = discord.Embed(
                        title="✨ Nova Habilidade de Trilha Desbloqueada!",
                        description=f"**{trilha}** — {hab_nome}",
                        color=0x27AE60
                    )
                    embed_trilha_add.add_field(
                        name="📖 Descrição",
                        value=hab_desc,
                        inline=False
                    )
                    embed_trilha_add.set_footer(text=FOOTER_TEXT)
                    await interaction.followup.send(embed=embed_trilha_add)

        # Se é combatente e ganhou novo poder genérico, oferecer seleção
        elif self.poder_novo and self.nex_novo in PODERES_POR_NEX_COMBATENTE:
            opcoes_poder = PODERES_POR_NEX_COMBATENTE[self.nex_novo]

            embed_sele = discord.Embed(
                title="⚔️ Escolha seu Novo Poder de Combatente",
                description=f"**{ficha['nome']}**, você desbloqueou um novo poder ao atingir NEX {self.nex_novo}%!\n\nEscolha uma das 3 opções abaixo:",
                color=0xFF6B6B
            )

            for i, poder in enumerate(opcoes_poder, 1):
                desc = PODERES_COMBATENTE.get(
                    poder, "Descrição não disponível")
                embed_sele.add_field(
                    name=f"{i}. {poder}",
                    value=desc[:200] + "..." if len(desc) > 200 else desc,
                    inline=False
                )

            embed_sele.set_footer(text=FOOTER_TEXT)

            view_poder = _SelecionarPoder(
                user_id=str(interaction.user.id),
                opcoes_poder=opcoes_poder,
            )
            await interaction.followup.send(embed=embed_sele, view=view_poder)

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


# ─── VIEW DE SELEÇÃO DE TRILHA ────────────────────────────────────────────────

class _SelecionarTrilha(discord.ui.View):
    def __init__(self, user_id: str, trilhas: list[str]):
        super().__init__(timeout=300)  # 5 minutos para escolher
        self.user_id = user_id
        self.trilhas = trilhas
        self.selecionado = False

        # Cria um Select dropdown com as opções de trilha
        select = discord.ui.Select(
            placeholder="Escolha sua trilha...",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(
                    label=trilha[:100],
                    value=trilha,
                    description="Especialização de combate"[:100]
                )
                for trilha in trilhas
            ]
        )
        select.callback = self._selecionar_trilha
        self.add_item(select)

    async def _selecionar_trilha(self, interaction: discord.Interaction):
        """Callback quando uma trilha é selecionada"""
        try:
            user_id_int = int(self.user_id)
        except ValueError:
            user_id_int = 0

        if interaction.user.id != user_id_int:
            await interaction.response.defer()
            return

        if self.selecionado:
            await interaction.response.defer()
            return

        self.selecionado = True
        self.stop()

        trilha_selecionada = interaction.data["values"][0]

        # Salva a trilha na ficha
        ok = await database.definir_trilha(self.user_id, trilha_selecionada)

        if not ok:
            await interaction.response.send_message(
                "❌ Erro ao selecionar trilha. Tente novamente.",
                ephemeral=True
            )
            return

        # Obtém a primeira habilidade da trilha
        hab_10 = TRILHAS_COMBATENTE[trilha_selecionada].get(10)
        if hab_10:
            hab_nome, hab_desc = hab_10

            embed_sucesso = discord.Embed(
                title="🗡️ Trilha Selecionada!",
                description=f"**{trilha_selecionada}** será sua especialização!",
                color=0xFF9500
            )
            embed_sucesso.add_field(
                name=f"✨ Primeira Habilidade — {hab_nome}",
                value=hab_desc,
                inline=False
            )
            embed_sucesso.add_field(
                name="📍 Próximas Habilidades",
                value=(
                    f"🔒 **NEX 40%** — {TRILHAS_COMBATENTE[trilha_selecionada][40][0]}\n"
                    f"🔒 **NEX 65%** — {TRILHAS_COMBATENTE[trilha_selecionada][65][0]}\n"
                    f"🔒 **NEX 99%** — {TRILHAS_COMBATENTE[trilha_selecionada][99][0]}"
                ),
                inline=False
            )
            embed_sucesso.set_footer(text=FOOTER_TEXT)

            # Desativa o select
            for item in self.children:
                item.disabled = True
            await interaction.message.edit(view=self)
            await interaction.response.send_message(embed=embed_sucesso)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


# ─── VIEW DE SELEÇÃO DE PODER ────────────────────────────────────────────────

class _SelecionarPoder(discord.ui.View):
    def __init__(self, user_id: str, opcoes_poder: list[str]):
        super().__init__(timeout=300)  # 5 minutos para escolher
        self.user_id = user_id
        self.opcoes_poder = opcoes_poder
        self.selecionado = False

        # Cria um Select dropdown com as opções de poder
        select = discord.ui.Select(
            placeholder="Escolha um poder...",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(
                    label=poder[:100],
                    value=poder,
                    description=PODERES_COMBATENTE.get(poder, "")[:100]
                )
                for poder in opcoes_poder
            ]
        )
        select.callback = self._selecionar_poder
        self.add_item(select)

    async def _selecionar_poder(self, interaction: discord.Interaction):
        """Callback quando um poder é selecionado"""
        try:
            user_id_int = int(self.user_id)
        except ValueError:
            user_id_int = 0

        if interaction.user.id != user_id_int:
            await interaction.response.defer()
            return

        if self.selecionado:
            await interaction.response.defer()
            return

        self.selecionado = True
        self.stop()

        poder_selecionado = interaction.data["values"][0]

        # Adiciona o poder à ficha
        ok = await database.adicionar_poder(self.user_id, poder_selecionado)

        if not ok:
            await interaction.response.send_message(
                "❌ Erro ao adicionar poder. Tente novamente.",
                ephemeral=True
            )
            return

        # Obtém descrição do poder
        desc_poder = PODERES_COMBATENTE.get(
            poder_selecionado, "Descrição não disponível")

        embed_sucesso = discord.Embed(
            title="⚔️ Poder Desbloqueado!",
            description=f"**{poder_selecionado}** foi adicionado aos seus poderes!",
            color=0x27AE60
        )
        embed_sucesso.add_field(
            name="📖 Descrição",
            value=desc_poder,
            inline=False
        )
        embed_sucesso.set_footer(text=FOOTER_TEXT)

        # Desativa o select
        for item in self.children:
            item.disabled = True
        await interaction.message.edit(view=self)
        await interaction.response.send_message(embed=embed_sucesso)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


async def setup(bot):
    await bot.add_cog(ProgressaoCog(bot))
