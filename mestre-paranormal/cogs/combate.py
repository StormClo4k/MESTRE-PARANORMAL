"""
Cog de combate — sistema de turno híbrido com habilidades reais das classes
Jogador declara habilidades → bot valida PE → jogador rola dados → bot envia ao Gemini
Baseado no sistema oficial Ordem Paranormal RPG v1.3
"""
import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional
import re
import database
from config import COR_EMBED, FOOTER_TEXT
from classes import DADOS_CLASSES as CLASSES_DATA


def _barra(atual: int, maximo: int, tamanho: int = 10) -> str:
    cheio = int((atual / maximo) * tamanho) if maximo > 0 else 0
    return "█" * cheio + "░" * (tamanho - cheio)


def _cor_vida(atual: int, maximo: int) -> int:
    pct = atual / maximo if maximo > 0 else 0
    if pct > 0.5:
        return 0x228B22
    if pct > 0.25:
        return 0xFF8C00
    return 0x8B0000


def _extrair_custo_pe(descricao: str) -> int:
    """Extrai o custo de PE de uma descrição de habilidade"""
    match = re.search(r'(\d+)\s*PE', descricao)
    return int(match.group(1)) if match else 0


def _montar_habilidades_turno(ficha: dict) -> list[dict]:
    """
    Monta a lista de habilidades disponíveis para o turno atual.
    Retorna lista de {nome, custo_pe, efeito, disponivel, tipo}
    """
    classe = ficha["classe"]
    nex = ficha["nex"]
    trilha = ficha.get("trilha", "") or ""
    habilidades_salvas = ficha.get("habilidades", [])
    pe_atual = ficha["pe_atual"]
    dados_classe = CLASSES_DATA.get(classe, {})

    habs = []

    # Ataque básico — sempre disponível
    habs.append({
        "nome": "Ataque Básico",
        "custo_pe": 0,
        "efeito": "Ataque simples sem custo de PE",
        "disponivel": True,
        "tipo": "ataque",
        "dados": "1d20 + atributo para acerto | dados da arma para dano"
    })

    # Habilidade especial da classe
    if classe == "Combatente":
        ataque_esp = dados_classe.get("ataque_especial", {})
        for nex_req, info in sorted(ataque_esp.items(), reverse=True):
            if nex >= nex_req:
                habs.append({
                    "nome": f"Ataque Especial ({info['bonus']})",
                    "custo_pe": info["pe"],
                    "efeito": f"Gaste {info['pe']} PE para {info['bonus']} em ataque OU dano (distribua como quiser)",
                    "disponivel": pe_atual >= info["pe"],
                    "tipo": "ataque_especial",
                    "dados": "1d20 + atributo para acerto | dados da arma + bônus para dano"
                })
                break

    elif classe == "Especialista":
        perito = dados_classe.get("perito", {})
        for nex_req, info in sorted(perito.items(), reverse=True):
            if nex >= nex_req:
                habs.append({
                    "nome": "Eclético",
                    "custo_pe": 2,
                    "efeito": "2 PE → ser tratado como treinado em qualquer perícia neste teste",
                    "disponivel": pe_atual >= 2,
                    "tipo": "pericia",
                    "dados": "1d20 + atributo + bônus de treinado"
                })
                habs.append({
                    "nome": f"Perito (+{info['dado']})",
                    "custo_pe": info["pe"],
                    "efeito": f"{info['pe']} PE → +{info['dado']} em uma perícia treinada",
                    "disponivel": pe_atual >= info["pe"],
                    "tipo": "pericia",
                    "dados": f"1d20 + atributo + {info['dado']} de bônus"
                })
                break

    elif classe == "Ocultista":
        rituais = dados_classe.get("rituais_por_nex", {})
        circulo = 1
        for nex_req, c in sorted(rituais.items(), reverse=True):
            if nex >= nex_req:
                circulo = c
                break
        habs.append({
            "nome": f"Ritual (até {circulo}º círculo)",
            "custo_pe": 2,
            "efeito": f"Conjura um ritual de até {circulo}º círculo. Custo varia por ritual.",
            "disponivel": pe_atual >= 2,
            "tipo": "ritual",
            "dados": "Varia por ritual — consulte a lista de rituais"
        })

    # Poderes da trilha
    if trilha:
        trilha_dados = dados_classe.get("trilhas", {}).get(trilha, {})
        poderes_trilha = trilha_dados.get("poderes", {})
        for nex_req, (nome_p, desc_p) in sorted(poderes_trilha.items()):
            if nex >= nex_req:
                custo = _extrair_custo_pe(desc_p)
                # Determina tipo baseado na descrição
                tipo = "passivo"
                if "ataque" in desc_p.lower() or "dano" in desc_p.lower():
                    tipo = "ataque"
                elif "PE" in desc_p:
                    tipo = "ativo"

                habs.append({
                    "nome": f"[{trilha}] {nome_p}",
                    "custo_pe": custo,
                    "efeito": desc_p[:150] + ("..." if len(desc_p) > 150 else ""),
                    "disponivel": pe_atual >= custo if custo > 0 else True,
                    "tipo": tipo,
                    "dados": "Varia pela habilidade"
                })

    # Poderes escolhidos
    poderes_todos = dados_classe.get("poderes", {})
    for hab in habilidades_salvas:
        info = poderes_todos.get(hab, {})
        desc = info.get("descricao", "")
        custo = _extrair_custo_pe(desc)

        tipo = "passivo"
        if "ataque" in desc.lower() or "dano" in desc.lower():
            tipo = "ataque"
        elif "PE" in desc:
            tipo = "ativo"

        habs.append({
            "nome": hab,
            "custo_pe": custo,
            "efeito": desc[:150] + ("..." if len(desc) > 150 else ""),
            "disponivel": pe_atual >= custo if custo > 0 else True,
            "tipo": tipo,
            "dados": "Varia pela habilidade"
        })

    return habs


# ─── VIEW: SELEÇÃO DE HABILIDADES ─────────────────────────────────────────────

class SelecaoHabilidadesView(discord.ui.View):
    """Painel de seleção de habilidades para o turno"""

    def __init__(self, user_id: str, ficha: dict, inimigos: list, canal):
        super().__init__(timeout=180)
        self.user_id = user_id
        self.ficha = ficha
        self.inimigos = inimigos
        self.canal = canal
        self.habilidades_selecionadas: list[dict] = []
        self.pe_gasto = 0
        self.confirmado = False

        self.habs_disponiveis = _montar_habilidades_turno(ficha)
        self._montar_botoes()

    def _montar_botoes(self):
        self.clear_items()

        # Botões de habilidades (máx 4 por vez para caber no Discord)
        habs_ativas = [
            h for h in self.habs_disponiveis if h["tipo"] != "passivo"][:4]
        for hab in habs_ativas:
            selecionada = any(h["nome"] == hab["nome"]
                              for h in self.habilidades_selecionadas)
            btn = discord.ui.Button(
                label=f"{'✅ ' if selecionada else ''}{hab['nome'][:40]}"
                + (f" ({hab['custo_pe']} PE)" if hab["custo_pe"] > 0 else ""),
                style=discord.ButtonStyle.success if selecionada else (
                    discord.ButtonStyle.primary if hab["disponivel"] else discord.ButtonStyle.secondary
                ),
                disabled=not hab["disponivel"] and not selecionada,
                row=0
            )
            btn.callback = self._fazer_callback_hab(hab)
            self.add_item(btn)

        # Botão confirmar
        btn_confirmar = discord.ui.Button(
            label=f"⚔️ Confirmar Turno" +
            (f" ({self.pe_gasto} PE)" if self.pe_gasto > 0 else ""),
            style=discord.ButtonStyle.danger,
            disabled=len(self.habilidades_selecionadas) == 0,
            row=1
        )
        btn_confirmar.callback = self._confirmar
        self.add_item(btn_confirmar)

        # Botão cancelar
        btn_cancelar = discord.ui.Button(
            label="❌ Cancelar",
            style=discord.ButtonStyle.secondary,
            row=1
        )
        btn_cancelar.callback = self._cancelar
        self.add_item(btn_cancelar)

    def _fazer_callback_hab(self, hab: dict):
        async def callback(interaction: discord.Interaction):
            if str(interaction.user.id) != self.user_id:
                await interaction.response.send_message("Este painel não é seu.", ephemeral=True)
                return

            # Toggle: adiciona ou remove da seleção
            ja_selecionada = any(h["nome"] == hab["nome"]
                                 for h in self.habilidades_selecionadas)
            if ja_selecionada:
                self.habilidades_selecionadas = [
                    h for h in self.habilidades_selecionadas if h["nome"] != hab["nome"]
                ]
                self.pe_gasto -= hab["custo_pe"]
            else:
                # Verifica se tem PE para adicionar mais essa
                novo_pe = self.pe_gasto + hab["custo_pe"]
                if novo_pe > self.ficha["pe_atual"]:
                    await interaction.response.send_message(
                        f"❌ PE insuficiente! Esse combo custaria **{novo_pe} PE** mas você tem **{self.ficha['pe_atual']} PE**.",
                        ephemeral=True
                    )
                    return
                self.habilidades_selecionadas.append(hab)
                self.pe_gasto += hab["custo_pe"]

            self._montar_botoes()
            await interaction.response.edit_message(
                embed=self._montar_embed(),
                view=self
            )
        return callback

    async def _confirmar(self, interaction: discord.Interaction):
        if str(interaction.user.id) != self.user_id:
            await interaction.response.send_message("Este painel não é seu.", ephemeral=True)
            return
        if not self.habilidades_selecionadas:
            await interaction.response.send_message("Selecione pelo menos uma habilidade!", ephemeral=True)
            return

        self.confirmado = True
        self.stop()

        for item in self.children:
            item.disabled = True
        await interaction.message.edit(view=self)

        # Monta instruções de dados para o jogador
        await self._enviar_instrucoes_dados(interaction)

    async def _cancelar(self, interaction: discord.Interaction):
        if str(interaction.user.id) != self.user_id:
            await interaction.response.send_message("Este painel não é seu.", ephemeral=True)
            return
        self.stop()
        for item in self.children:
            item.disabled = True
        await interaction.message.edit(view=self)
        await interaction.response.send_message("Turno cancelado.", ephemeral=True)

    async def _enviar_instrucoes_dados(self, interaction: discord.Interaction):
        """Envia as instruções de quais dados o jogador deve rolar"""
        ficha = self.ficha
        atributos = ficha.get("atributos", {})

        embed = discord.Embed(
            title="🎲 Role os Dados!",
            description=f"**Combo selecionado para este turno:**",
            color=0xF39C12
        )

        # Lista habilidades selecionadas
        for hab in self.habilidades_selecionadas:
            embed.add_field(
                name=f"{'⚔️' if hab['tipo'] == 'ataque' else '✨'} {hab['nome']}"
                + (f" — {hab['custo_pe']} PE" if hab['custo_pe']
                   > 0 else " — passivo"),
                value=hab['efeito'][:100],
                inline=False
            )

        if self.pe_gasto > 0:
            embed.add_field(
                name="🔵 PE a ser gasto",
                value=f"**{self.pe_gasto} PE** | Restará: {ficha['pe_atual'] - self.pe_gasto}/{ficha['pe_max']} PE",
                inline=False
            )

        # Instruções de dados baseadas no combo
        instrucoes = self._montar_instrucoes_dados(atributos)
        embed.add_field(
            name="🎲 O que rolar:",
            value=instrucoes,
            inline=False
        )

        # Inimigos disponíveis
        if self.inimigos:
            alvos = "\n".join(
                f"• **{i['nome']}** — {i['pv_atual']}/{i['pv_max']} PV"
                for i in self.inimigos
            )
            embed.add_field(name="👹 Alvos disponíveis",
                            value=alvos, inline=False)

        embed.add_field(
            name="📝 Como informar o resultado",
            value=(
                "Use `/jogar` descrevendo sua ação com os resultados:\n"
                "Exemplo: *`/jogar Uso Ataque Especial +10, rolei 18 no ataque e 7 de dano no cultista`*\n\n"
                "O Mestre aplicará as regras e narrará o resultado!"
            ),
            inline=False
        )
        embed.set_footer(
            text=f"{FOOTER_TEXT} | PE será deduzido automaticamente ao usar /jogar")

        # Deduz o PE imediatamente ao confirmar o turno
        if self.pe_gasto > 0:
            novo_pe = max(0, ficha["pe_atual"] - self.pe_gasto)
            await database.atualizar_status_personagem(
                self.user_id, ficha["pv_atual"], novo_pe, ficha["san_atual"]
            )

        await interaction.response.send_message(embed=embed)

    def _montar_instrucoes_dados(self, atributos: dict) -> str:
        """Monta texto com instruções de quais dados rolar"""
        classe = self.ficha["classe"]
        linhas = []

        tem_ataque = any(h["tipo"] in ["ataque", "ataque_especial"]
                         for h in self.habilidades_selecionadas)
        tem_ritual = any(
            h["tipo"] == "ritual" for h in self.habilidades_selecionadas)

        if tem_ataque:
            for_, agi = atributos.get(
                "Força", 0), atributos.get("Agilidade", 0)
            if classe == "Combatente":
                linhas.append(
                    f"**Acerto corpo a corpo:** 1d20 + Força ({for_}) = 1d20+{for_}")
                linhas.append(
                    f"**Acerto à distância:** 1d20 + Agilidade ({agi}) = 1d20+{agi}")
                linhas.append("**Dano:** dados da arma + Força")

                # Bônus do Ataque Especial
                for hab in self.habilidades_selecionadas:
                    if hab["tipo"] == "ataque_especial":
                        match = re.search(r'\+(\d+)', hab["nome"])
                        if match:
                            bonus = int(match.group(1))
                            linhas.append(
                                f"**+{bonus} do Ataque Especial:** aplique em acerto OU dano")

            elif classe == "Especialista":
                linhas.append(
                    f"**Acerto:** 1d20 + Agilidade ({agi}) = 1d20+{agi}")
                linhas.append("**Dano:** dados da arma + Agilidade")

            elif classe == "Ocultista":
                pre = atributos.get("Presença", 0)
                linhas.append(
                    f"**Acerto com ocultismo:** 1d20 + Presença ({pre}) = 1d20+{pre}")
                linhas.append("**Dano do ritual:** depende do ritual usado")

        elif tem_ritual:
            linhas.append(
                "**Ritual:** consulte a descrição do ritual para dados e efeitos")
            linhas.append("**Acerto/Resistência:** DT varia por ritual")

        else:
            linhas.append(
                "**Teste de perícia:** 1d20 + atributo-base da perícia")

        linhas.append(
            "\n*Use `/dado` para rolar qualquer dado! Ex: `/dado 1d20`, `/dado 2d6+3`*")
        return "\n".join(linhas)

    def _montar_embed(self) -> discord.Embed:
        ficha = self.ficha
        pe_atual = ficha["pe_atual"]

        embed = discord.Embed(
            title="⚔️ Seu Turno — Selecione as Habilidades",
            description=(
                f"**{ficha['nome']}** | {ficha['classe']} | NEX {ficha['nex']}%\n"
                f"❤️ {ficha['pv_atual']}/{ficha['pv_max']} PV | "
                f"🔵 {pe_atual}/{ficha['pe_max']} PE | "
                f"🧠 {ficha['san_atual']}/{ficha['san_max']} SAN"
            ),
            color=COR_EMBED
        )

        # Inimigos
        if self.inimigos:
            alvos = "\n".join(
                f"👹 **{i['nome']}** — `{_barra(i['pv_atual'], i['pv_max'], 8)}` {i['pv_atual']}/{i['pv_max']} PV"
                for i in self.inimigos
            )
            embed.add_field(name="🎯 Inimigos Ativos",
                            value=alvos, inline=False)

        # Habilidades disponíveis
        habs_ativas = [
            h for h in self.habs_disponiveis if h["tipo"] != "passivo"]
        if habs_ativas:
            linhas = []
            for hab in habs_ativas:
                selecionada = any(h["nome"] == hab["nome"]
                                  for h in self.habilidades_selecionadas)
                status = "✅" if selecionada else (
                    "🔓" if hab["disponivel"] else "❌")
                custo = f" ({hab['custo_pe']} PE)" if hab["custo_pe"] > 0 else " (passivo)"
                linhas.append(
                    f"{status} **{hab['nome']}**{custo}\n↳ {hab['efeito'][:80]}...")
            embed.add_field(
                name="⚔️ Habilidades Disponíveis",
                value="\n\n".join(linhas),
                inline=False
            )

        # Resumo da seleção atual
        if self.habilidades_selecionadas:
            embed.add_field(
                name=f"🎯 Combo Selecionado ({self.pe_gasto} PE total)",
                value="\n".join(
                    f"• {h['nome']}" for h in self.habilidades_selecionadas),
                inline=False
            )

        embed.set_footer(
            text="✅ Selecionado | 🔓 Disponível | ❌ PE insuficiente")
        return embed

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


# ─── AUTOCOMPLETE ─────────────────────────────────────────────────────────────

async def _autocomplete_inimigo(
    interaction: discord.Interaction, current: str
) -> list[app_commands.Choice[str]]:
    aventura = await database.obter_aventura_ativa(str(interaction.user.id))
    if not aventura:
        return []
    inimigos = await database.listar_inimigos_ativos(aventura["id"])
    return [
        app_commands.Choice(
            name=f"{i['nome']} [{i['pv_atual']}/{i['pv_max']} PV]",
            value=str(i["id"])
        )
        for i in inimigos if current.lower() in i["nome"].lower()
    ][:25]


# ─── COG ──────────────────────────────────────────────────────────────────────

class CombateCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def _embed(self, titulo: str, descricao: str, cor: int = COR_EMBED) -> discord.Embed:
        embed = discord.Embed(title=titulo, description=descricao, color=cor)
        embed.set_footer(text=FOOTER_TEXT)
        return embed

    @app_commands.command(
        name="inimigo",
        description="Registra um inimigo no combate para rastrear seus PV"
    )
    @app_commands.describe(
        nome="Nome ou tipo do inimigo (ex: Cultista, Sombra)",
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
        ficha = await database.obter_personagem(str(interaction.user.id))
        aventura = await database.obter_aventura_ativa(str(interaction.user.id))

        if not ficha:
            await interaction.response.send_message(
                embed=self._embed(
                    "❌ Sem Ficha", "Use `/ficha` para criar seu personagem."),
                ephemeral=True
            )
            return
        if not aventura or aventura["status"] != "ativa":
            await interaction.response.send_message(
                embed=self._embed(
                    "❌ Sem Aventura", "Use `/aventura` para iniciar uma aventura."),
                ephemeral=True
            )
            return

        inimigo_id = await database.registrar_inimigo(aventura["id"], nome.strip(), pv, descricao.strip())

        embed = discord.Embed(title="👹 Inimigo Registrado!", color=0x8B0000)
        embed.add_field(name="Nome", value=f"**{nome}**", inline=True)
        embed.add_field(
            name="❤️ PV", value=f"`{_barra(pv, pv)}` {pv}/{pv}", inline=True)
        embed.add_field(name="🆔 ID", value=f"`#{inimigo_id}`", inline=True)
        if descricao:
            embed.add_field(name="📋 Descrição", value=descricao, inline=False)
        embed.add_field(
            name="💡 Próximo passo",
            value="Use `/atacar` para abrir o painel de combate por turno.",
            inline=False
        )
        embed.set_footer(text=FOOTER_TEXT)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(
        name="atacar",
        description="Abre o painel de combate por turno — selecione habilidades e receba instruções de dados"
    )
    async def atacar(self, interaction: discord.Interaction):
        """Painel de combate por turno com seleção de habilidades"""
        ficha = await database.obter_personagem(str(interaction.user.id))
        if not ficha:
            await interaction.response.send_message(
                embed=self._embed(
                    "❌ Sem Ficha", "Use `/ficha` para criar seu personagem."),
                ephemeral=True
            )
            return

        aventura = await database.obter_aventura_ativa(str(interaction.user.id))
        if not aventura:
            aventura = await database.obter_aventura_como_membro(str(interaction.user.id))
        if not aventura or aventura["status"] != "ativa":
            await interaction.response.send_message(
                embed=self._embed("❌ Sem Aventura Ativa",
                                  "Use `/aventura` para iniciar uma aventura."),
                ephemeral=True
            )
            return

        inimigos = await database.listar_inimigos_ativos(aventura["id"])

        view = SelecaoHabilidadesView(
            user_id=str(interaction.user.id),
            ficha=ficha,
            inimigos=inimigos,
            canal=interaction.channel
        )

        await interaction.response.send_message(
            embed=view._montar_embed(),
            view=view
        )

    @app_commands.command(
        name="dano",
        description="Aplica dano a um inimigo rastreado"
    )
    @app_commands.describe(
        alvo="ID ou nome do inimigo",
        valor="Quantidade de dano a aplicar",
        motivo="Motivo do dano (opcional)"
    )
    @app_commands.autocomplete(alvo=_autocomplete_inimigo)
    async def dano(
        self,
        interaction: discord.Interaction,
        alvo: str,
        valor: app_commands.Range[int, 1, 9999],
        motivo: str = ""
    ):
        """Aplica dano manualmente a um inimigo após o jogador informar o resultado"""
        aventura = await database.obter_aventura_ativa(str(interaction.user.id))
        if not aventura:
            aventura = await database.obter_aventura_como_membro(str(interaction.user.id))
        if not aventura:
            await interaction.response.send_message(
                embed=self._embed("❌ Sem Aventura", "Nenhuma aventura ativa."),
                ephemeral=True
            )
            return

        # Resolve o alvo
        inimigo = None
        if alvo.isdigit():
            inimigo = await database.obter_inimigo(int(alvo))
            if inimigo and (inimigo["aventura_id"] != aventura["id"] or inimigo["derrotado"]):
                inimigo = None

        if not inimigo:
            ativos = await database.listar_inimigos_ativos(aventura["id"])
            matches = [i for i in ativos if alvo.lower() in i["nome"].lower()]
            if len(matches) == 1:
                inimigo = matches[0]
            elif len(matches) > 1:
                lista = "\n".join(
                    f"• {i['nome']} (`#{i['id']}`)" for i in matches)
                await interaction.response.send_message(
                    embed=self._embed("❓ Qual inimigo?",
                                      f"Encontrei mais de um:\n{lista}"),
                    ephemeral=True
                )
                return
            else:
                ativos = await database.listar_inimigos_ativos(aventura["id"])
                if ativos:
                    lista = "\n".join(
                        f"• {i['nome']} (`#{i['id']}`)" for i in ativos)
                    await interaction.response.send_message(
                        embed=self._embed(
                            "❌ Inimigo não encontrado", f"Inimigos ativos:\n{lista}"),
                        ephemeral=True
                    )
                else:
                    await interaction.response.send_message(
                        embed=self._embed(
                            "❌ Sem inimigos", "Use `/inimigo` para registrar um adversário."),
                        ephemeral=True
                    )
                return

        pv_antes = inimigo["pv_atual"]
        inimigo_atualizado = await database.aplicar_dano_inimigo(inimigo["id"], valor)
        pv_depois = inimigo_atualizado["pv_atual"]
        pv_max = inimigo_atualizado["pv_max"]

        cor = _cor_vida(pv_depois, pv_max)
        embed = discord.Embed(color=cor)

        if inimigo_atualizado["derrotado"]:
            embed.title = f"💀 {inimigo['nome']} foi derrotado!"
            embed.description = (
                f"**{valor} de dano** aplicado" +
                (f" — *{motivo}*" if motivo else "") + "\n\n"
                f"~~{pv_antes} PV~~ → **0 PV** — Eliminado do combate!"
            )
            embed.color = 0xFFD700
        else:
            embed.title = f"💥 Dano Aplicado — {inimigo['nome']}"
            barra = _barra(pv_depois, pv_max)
            embed.description = (
                f"**{valor} de dano**" +
                (f" — *{motivo}*" if motivo else "") + "\n\n"
                f"❤️ `{barra}` {pv_antes} → **{pv_depois}/{pv_max} PV**"
            )

        embed.set_footer(text=FOOTER_TEXT)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(
        name="combate",
        description="Exibe o painel de combate — seus recursos e todos os inimigos"
    )
    async def combate(self, interaction: discord.Interaction):
        ficha = await database.obter_personagem(str(interaction.user.id))
        if not ficha:
            await interaction.response.send_message(
                embed=self._embed(
                    "❌ Sem Ficha", "Use `/ficha` para criar seu personagem."),
                ephemeral=True
            )
            return

        aventura = await database.obter_aventura_ativa(str(interaction.user.id))
        if not aventura:
            aventura = await database.obter_aventura_como_membro(str(interaction.user.id))

        cor = _cor_vida(ficha["pv_atual"], ficha["pv_max"])
        embed = discord.Embed(title="⚔️ Painel de Combate", color=cor)
        embed.set_thumbnail(url=interaction.user.display_avatar.url)

        # Status do personagem
        embed.add_field(
            name=f"🧑 {ficha['nome']} — {ficha['classe']}",
            value=(
                f"❤️ `{_barra(ficha['pv_atual'], ficha['pv_max'])}` {ficha['pv_atual']}/{ficha['pv_max']} PV\n"
                f"🔵 `{_barra(ficha['pe_atual'], ficha['pe_max'])}` {ficha['pe_atual']}/{ficha['pe_max']} PE\n"
                f"🧠 `{_barra(ficha['san_atual'], ficha['san_max'])}` {ficha['san_atual']}/{ficha['san_max']} SAN"
            ),
            inline=False
        )

        # Habilidades rápidas
        habs = _montar_habilidades_turno(ficha)
        habs_ativas = [h for h in habs if h["tipo"] != "passivo"]
        if habs_ativas:
            linhas = []
            for h in habs_ativas[:6]:
                status = "✅" if h["disponivel"] else "❌"
                custo = f" ({h['custo_pe']} PE)" if h["custo_pe"] > 0 else ""
                linhas.append(f"{status} **{h['nome']}**{custo}")
            embed.add_field(
                name="⚔️ Habilidades",
                value="\n".join(linhas),
                inline=True
            )

        # Atributos resumidos
        atributos = ficha.get("atributos", {})
        embed.add_field(
            name="📊 Atributos",
            value="\n".join(f"**{k[:3]}:** {v}" for k, v in atributos.items()),
            inline=True
        )

        # Inimigos
        if not aventura:
            embed.add_field(name="👹 Inimigos",
                            value="*Sem aventura ativa.*", inline=False)
        else:
            todos = await database.listar_todos_inimigos(aventura["id"])
            if not todos:
                embed.add_field(
                    name="👹 Inimigos",
                    value="*Nenhum registrado. Use `/inimigo` para adicionar.*",
                    inline=False
                )
            else:
                ativos = [i for i in todos if not i["derrotado"]]
                derrotados = [i for i in todos if i["derrotado"]]

                if ativos:
                    linhas = []
                    for i in ativos:
                        barra = _barra(i["pv_atual"], i["pv_max"])
                        pct = int(i["pv_atual"] / i["pv_max"] *
                                  100) if i["pv_max"] > 0 else 0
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
                        value="\n".join(
                            f"~~{i['nome']}~~" for i in derrotados),
                        inline=False
                    )

            embed.add_field(
                name="📖 Aventura",
                value=f"**{aventura['titulo']}**",
                inline=False
            )

        embed.set_footer(
            text=f"{FOOTER_TEXT} | /atacar → painel de turno | /dano → aplica dano | /inimigo → registrar inimigo"
        )
        await interaction.response.send_message(embed=embed)


async def setup(bot):
    await bot.add_cog(CombateCog(bot))
