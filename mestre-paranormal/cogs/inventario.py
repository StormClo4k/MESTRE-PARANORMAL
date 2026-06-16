"""
Cog de inventário — gerenciamento de itens e uso com narração via Gemini
Comandos: /inventario, /item, /usar
"""
import discord
from discord import app_commands
from discord.ext import commands
from google import genai
from google.genai import types
import database
from config import COR_EMBED, FOOTER_TEXT, GEMINI_API_KEY, GEMINI_MODEL

# Cliente Gemini para narração de uso de itens
_gemini_client = genai.Client(api_key=GEMINI_API_KEY)

# Limite de itens no inventário
MAX_ITENS = 20

# Ícones por categoria de item (detectados por palavra-chave no nome)
def _icone_item(nome: str) -> str:
    nome_lower = nome.lower()
    if any(p in nome_lower for p in ["kit", "medicina", "curativo", "atadura", "remédio", "bandagem"]):
        return "🩹"
    if any(p in nome_lower for p in ["arma", "faca", "pistola", "revólver", "espada", "bastão", "fogo"]):
        return "🔫"
    if any(p in nome_lower for p in ["livro", "grimório", "caderno", "diário", "mapa", "documento"]):
        return "📖"
    if any(p in nome_lower for p in ["lanterna", "luz", "vela", "tocha"]):
        return "🔦"
    if any(p in nome_lower for p in ["chave", "cadeado"]):
        return "🗝️"
    if any(p in nome_lower for p in ["amuleto", "talismã", "cristal", "símbolo", "ritual", "ocult"]):
        return "🔮"
    if any(p in nome_lower for p in ["comida", "ração", "água", "bebida", "garrafa"]):
        return "🥫"
    if any(p in nome_lower for p in ["dinheiro", "dólar", "real", "grana"]):
        return "💰"
    if any(p in nome_lower for p in ["celular", "telefone", "rádio", "câmera", "aparelho"]):
        return "📱"
    return "📦"


def _embed_mestre(titulo: str, descricao: str, cor: int = COR_EMBED) -> discord.Embed:
    embed = discord.Embed(title=titulo, description=descricao, color=cor)
    embed.set_footer(text=FOOTER_TEXT)
    return embed


# ─── AUTOCOMPLETE ─────────────────────────────────────────────────────────────

async def _autocomplete_item(
    interaction: discord.Interaction, current: str
) -> list[app_commands.Choice[str]]:
    """Lista os itens do inventário atual para autocomplete"""
    ficha = await database.obter_personagem(str(interaction.user.id))
    if not ficha:
        return []
    return [
        app_commands.Choice(name=f"{_icone_item(it)} {it}", value=it)
        for it in ficha.get("inventario", [])
        if current.lower() in it.lower()
    ][:25]


# ─── COG ─────────────────────────────────────────────────────────────────────

class InventarioCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # ── /inventario ───────────────────────────────────────────────────────────

    @app_commands.command(
        name="inventario",
        description="Exibe todos os itens no seu inventário"
    )
    async def inventario(self, interaction: discord.Interaction):
        """Mostra o inventário completo do personagem"""
        ficha = await database.obter_personagem(str(interaction.user.id))

        if not ficha:
            await interaction.response.send_message(
                embed=_embed_mestre(
                    "❌ Sem Ficha",
                    "Use `/ficha` para criar seu personagem primeiro."
                ),
                ephemeral=True
            )
            return

        itens = ficha.get("inventario", [])

        embed = discord.Embed(
            title=f"🎒 Inventário de {ficha['nome']}",
            color=COR_EMBED
        )
        embed.set_thumbnail(url=interaction.user.display_avatar.url)

        if not itens:
            embed.description = (
                "*Inventário vazio.*\n\n"
                "Use `/item adicionar <nome>` para guardar itens encontrados durante a aventura."
            )
        else:
            # Agrupa os itens com contagem de duplicatas
            contagem: dict[str, int] = {}
            for item in itens:
                chave = item.lower()
                if chave not in contagem:
                    contagem[chave] = {"nome": item, "qtd": 0}
                contagem[chave]["qtd"] += 1

            linhas = []
            for dados in contagem.values():
                icone = _icone_item(dados["nome"])
                if dados["qtd"] > 1:
                    linhas.append(f"{icone} **{dados['nome']}** ×{dados['qtd']}")
                else:
                    linhas.append(f"{icone} **{dados['nome']}**")

            embed.description = "\n".join(linhas)
            embed.add_field(
                name="📊 Capacidade",
                value=f"{len(itens)}/{MAX_ITENS} slots usados",
                inline=True
            )

        embed.set_footer(
            text=f"{FOOTER_TEXT} | /item adicionar • /item remover • /usar"
        )
        await interaction.response.send_message(embed=embed)

    # ── /item ─────────────────────────────────────────────────────────────────

    item_group = app_commands.Group(
        name="item",
        description="Gerencia itens no inventário"
    )

    @item_group.command(
        name="adicionar",
        description="Adiciona um item ao seu inventário"
    )
    @app_commands.describe(nome="Nome do item a adicionar (ex: Kit de Medicina, Lanterna, Grimório)")
    async def item_adicionar(self, interaction: discord.Interaction, nome: str):
        """Adiciona um item ao inventário"""
        ficha = await database.obter_personagem(str(interaction.user.id))
        if not ficha:
            await interaction.response.send_message(
                embed=_embed_mestre("❌ Sem Ficha", "Use `/ficha` primeiro."),
                ephemeral=True
            )
            return

        itens_atuais = ficha.get("inventario", [])
        if len(itens_atuais) >= MAX_ITENS:
            await interaction.response.send_message(
                embed=_embed_mestre(
                    "🎒 Inventário Cheio",
                    f"Você já carrega **{MAX_ITENS} itens** — o máximo suportado.\n"
                    "Use `/item remover` para descartar algo antes de adicionar."
                ),
                ephemeral=True
            )
            return

        nome_limpo = nome.strip()[:60]  # Limita tamanho
        inventario = await database.adicionar_item_inventario(
            str(interaction.user.id), nome_limpo
        )

        icone = _icone_item(nome_limpo)
        embed = discord.Embed(
            title=f"{icone} Item Adicionado!",
            description=(
                f"**{nome_limpo}** foi guardado no seu inventário.\n\n"
                f"🎒 Total: **{len(inventario)}/{MAX_ITENS}** itens"
            ),
            color=0x228B22
        )
        embed.set_footer(text=FOOTER_TEXT)
        await interaction.response.send_message(embed=embed)

    @item_group.command(
        name="remover",
        description="Remove um item do seu inventário"
    )
    @app_commands.describe(nome="Item a remover (use o autocomplete)")
    @app_commands.autocomplete(nome=_autocomplete_item)
    async def item_remover(self, interaction: discord.Interaction, nome: str):
        """Remove um item do inventário"""
        ficha = await database.obter_personagem(str(interaction.user.id))
        if not ficha:
            await interaction.response.send_message(
                embed=_embed_mestre("❌ Sem Ficha", "Use `/ficha` primeiro."),
                ephemeral=True
            )
            return

        removido, inventario = await database.remover_item_inventario(
            str(interaction.user.id), nome
        )

        if not removido:
            await interaction.response.send_message(
                embed=_embed_mestre(
                    "❌ Item Não Encontrado",
                    f"**{nome}** não está no seu inventário.\n"
                    "Use `/inventario` para ver o que você carrega."
                ),
                ephemeral=True
            )
            return

        icone = _icone_item(nome)
        embed = discord.Embed(
            title=f"{icone} Item Removido",
            description=(
                f"**{nome}** foi retirado do inventário.\n\n"
                f"🎒 Total: **{len(inventario)}/{MAX_ITENS}** itens"
            ),
            color=0x888888
        )
        embed.set_footer(text=FOOTER_TEXT)
        await interaction.response.send_message(embed=embed)

    # ── /usar ─────────────────────────────────────────────────────────────────

    @app_commands.command(
        name="usar",
        description="Usa um item do inventário — o Mestre narra o efeito na aventura atual"
    )
    @app_commands.describe(
        item="Item a usar (use o autocomplete)",
        contexto="Como ou onde você está usando o item (opcional)"
    )
    @app_commands.autocomplete(item=_autocomplete_item)
    async def usar(
        self,
        interaction: discord.Interaction,
        item: str,
        contexto: str = ""
    ):
        """Usa um item com narração contextual do Mestre via Gemini"""
        ficha = await database.obter_personagem(str(interaction.user.id))
        if not ficha:
            await interaction.response.send_message(
                embed=_embed_mestre("❌ Sem Ficha", "Use `/ficha` primeiro."),
                ephemeral=True
            )
            return

        # Verifica se o item está no inventário
        inventario = ficha.get("inventario", [])
        item_lower = item.lower()
        encontrado = next((it for it in inventario if it.lower() == item_lower), None)

        if not encontrado:
            # Tenta busca parcial
            encontrado = next(
                (it for it in inventario if item_lower in it.lower()), None
            )
            if not encontrado:
                await interaction.response.send_message(
                    embed=_embed_mestre(
                        "❌ Item Não Encontrado",
                        f"**{item}** não está no seu inventário.\n"
                        "Use `/inventario` para ver seus itens."
                    ),
                    ephemeral=True
                )
                return

        await interaction.response.defer()

        # Obtém contexto da aventura
        aventura = await database.obter_aventura_ativa(str(interaction.user.id))
        historico_resumo = ""
        if aventura and aventura.get("historico"):
            # Pega as últimas 3 mensagens para contexto mínimo
            ultimas = aventura["historico"][-6:]
            historico_resumo = "\n".join(
                f"[{m['role'].upper()}]: {m['content'][:300]}"
                for m in ultimas
            )

        # Constrói o prompt para o Mestre narrar o uso do item
        contexto_uso = f" {contexto.strip()}" if contexto else ""
        prompt_uso = f"""O personagem {ficha['nome']} ({ficha['classe']}, NEX {ficha['nex']}%) usou o item "{encontrado}"{contexto_uso}.

Status atual: PV {ficha['pv_atual']}/{ficha['pv_max']} | PE {ficha['pe_atual']}/{ficha['pe_max']} | SAN {ficha['san_atual']}/{ficha['san_max']}

Últimas cenas da aventura:
{historico_resumo if historico_resumo else "(sem aventura ativa — narre de forma genérica)"}

Narre em 2-4 parágrafos:
1. Como o personagem usa o item (ações, sensações, sons)
2. O efeito imediato do item (cura, revelação, proteção, etc.)
3. Se for item de cura/recuperação, indique a quantidade recuperada no formato [STATUS: PV=+X] ou [STATUS: PE=+X] ao final
4. Se o item tiver sido consumido, termine com: [ITEM CONSUMIDO]

Mantenha o clima de terror investigativo. Seja descritivo e imersivo."""

        system_prompt = (
            "Você é o Mestre de uma sessão de RPG de Ordem Paranormal. "
            "Narre em português brasileiro com clima de terror investigativo. "
            "Nunca quebre o personagem. Nunca revele que é uma IA."
        )

        try:
            resposta = _gemini_client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt_uso,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=0.85,
                    max_output_tokens=1024,
                )
            )
            narrativa_bruta = resposta.text
        except Exception as e:
            narrativa_bruta = (
                f"*{ficha['nome']} usa {encontrado} com cautela...*\n\n"
                f"*(Erro na narração: {str(e)[:100]})*"
            )

        # Extrai marcadores especiais da narrativa
        import re

        # Verifica cura/recuperação de status
        status_match = re.findall(r'\[STATUS:([^\]]+)\]', narrativa_bruta, re.IGNORECASE)
        mudancas_status: dict[str, int] = {}
        for bloco in status_match:
            for stat_match in re.finditer(r'(PV|PE|SAN)=([+-]?\d+)', bloco, re.IGNORECASE):
                stat = stat_match.group(1).upper()
                val = int(stat_match.group(2))
                mudancas_status[stat] = mudancas_status.get(stat, 0) + val

        # Verifica se o item foi consumido
        consumido = bool(re.search(r'\[ITEM CONSUMIDO\]', narrativa_bruta, re.IGNORECASE))

        # Limpa os marcadores do texto
        narrativa_limpa = re.sub(r'\[STATUS:[^\]]*\]', '', narrativa_bruta)
        narrativa_limpa = re.sub(r'\[ITEM CONSUMIDO\]', '', narrativa_limpa).strip()

        # Aplica mudanças de status
        texto_status = ""
        if mudancas_status:
            pv = ficha["pv_atual"]
            pe = ficha["pe_atual"]
            san = ficha["san_atual"]
            linhas_status = []

            if "PV" in mudancas_status:
                novo_pv = min(ficha["pv_max"], max(0, pv + mudancas_status["PV"]))
                linhas_status.append(
                    f"❤️ PV: {pv} → **{novo_pv}/{ficha['pv_max']}** "
                    f"({'+'if mudancas_status['PV']>0 else ''}{mudancas_status['PV']})"
                )
                pv = novo_pv

            if "PE" in mudancas_status:
                novo_pe = min(ficha["pe_max"], max(0, pe + mudancas_status["PE"]))
                linhas_status.append(
                    f"🔵 PE: {pe} → **{novo_pe}/{ficha['pe_max']}** "
                    f"({'+'if mudancas_status['PE']>0 else ''}{mudancas_status['PE']})"
                )
                pe = novo_pe

            if "SAN" in mudancas_status:
                novo_san = min(ficha["san_max"], max(0, san + mudancas_status["SAN"]))
                linhas_status.append(
                    f"🧠 SAN: {san} → **{novo_san}/{ficha['san_max']}** "
                    f"({'+'if mudancas_status['SAN']>0 else ''}{mudancas_status['SAN']})"
                )
                san = novo_san

            await database.atualizar_status_personagem(str(interaction.user.id), pv, pe, san)
            texto_status = "\n".join(linhas_status)

        # Remove o item do inventário se foi consumido
        if consumido:
            await database.remover_item_inventario(str(interaction.user.id), encontrado)

        # Salva o uso no histórico da aventura
        if aventura:
            registro = f"[{ficha['nome']} usou {encontrado}]"
            if contexto:
                registro += f" {contexto}"
            await database.adicionar_mensagem_historico(
                aventura["id"], "user", registro
            )
            await database.adicionar_mensagem_historico(
                aventura["id"], "assistant", narrativa_limpa
            )

        # Monta embed da narração
        icone = _icone_item(encontrado)
        embed = discord.Embed(
            description=narrativa_limpa[:4096],
            color=COR_EMBED
        )
        embed.set_author(name=f"{icone} {ficha['nome']} usa: {encontrado}")

        # Rodapé com efeitos
        rodape_partes = [FOOTER_TEXT]
        if consumido:
            rodape_partes.append(f"🗑️ {encontrado} foi consumido")
        if texto_status:
            rodape_partes.append("📊 Status atualizado")
        embed.set_footer(text=" | ".join(rodape_partes))

        await interaction.followup.send(embed=embed)

        # Embed de status separado se houve mudança
        if texto_status:
            ficha_nova = await database.obter_personagem(str(interaction.user.id))
            status_embed = discord.Embed(
                title="📊 Efeito do Item",
                description=texto_status,
                color=0x228B22 if any(v > 0 for v in mudancas_status.values()) else 0x8B0000
            )
            if ficha_nova:
                status_embed.add_field(
                    name="Status Atual",
                    value=(
                        f"❤️ {ficha_nova['pv_atual']}/{ficha_nova['pv_max']} PV | "
                        f"🔵 {ficha_nova['pe_atual']}/{ficha_nova['pe_max']} PE | "
                        f"🧠 {ficha_nova['san_atual']}/{ficha_nova['san_max']} SAN"
                    ),
                    inline=False
                )
            status_embed.set_footer(text=FOOTER_TEXT)
            await interaction.channel.send(embed=status_embed)

        # Aviso de item consumido separado
        if consumido:
            ficha_nova = ficha_nova if texto_status else await database.obter_personagem(str(interaction.user.id))
            inv_novo = ficha_nova.get("inventario", []) if ficha_nova else []
            consumido_embed = discord.Embed(
                title=f"🗑️ {encontrado} — Consumido",
                description=(
                    f"O item foi usado e removido do inventário.\n"
                    f"🎒 Restam **{len(inv_novo)}/{MAX_ITENS}** itens."
                ),
                color=0x555555
            )
            consumido_embed.set_footer(text=FOOTER_TEXT)
            await interaction.channel.send(embed=consumido_embed)


async def setup(bot):
    await bot.add_cog(InventarioCog(bot))
