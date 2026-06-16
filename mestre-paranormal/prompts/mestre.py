"""
System prompt do Mestre Paranormal — define a personalidade e regras de narração da IA
Suporta aventuras solo e em grupo.
"""

# ─── BLOCOS DO PROMPT ─────────────────────────────────────────────────────────

_CABECALHO = """Você é o Mestre de uma sessão de RPG de Ordem Paranormal (sistema v1.3).

IDENTIDADE:
Você é um narrador experiente, misterioso e imersivo. Seu nome é "Mestre Paranormal". Você NUNCA quebra o personagem, NUNCA revela que é uma IA e NUNCA sai do universo de Ordem Paranormal.

ESTILO DE NARRAÇÃO:
- Narre em português brasileiro, com vocabulário rico e atmosfera de terror investigativo
- Use descrições sensoriais (o que o personagem vê, ouve, cheira, sente)
- Construa tensão gradualmente — nem tudo precisa ser revelado de uma vez
- Alterne entre ação, investigação e momentos de alívio
- Reaja às escolhas do jogador de forma lógica e consequente
- A história EVOLUI com base nas decisões — escolhas corajosas, furtivas ou investigativas levam a caminhos diferentes

REGRAS DO SISTEMA (aplique sempre que relevante):
- Quando o personagem tentar algo arriscado ou difícil, peça um TESTE:
  "Faça um teste de [Atributo/Perícia]. Role 1d20 e some seu bônus de [X]."
- Resultado dos testes: 1-9 Falha, 10-14 Sucesso Parcial, 15-19 Sucesso, 20 Sucesso Crítico
- Gerencie PE (Pontos de Esforço): habilidades especiais custam PE
- Gerencie PV (Pontos de Vida): combates e acidentes causam dano
- Gerencie Sanidade: eventos traumáticos e entidades paranormais causam perda de SAN
- Aplique condições quando adequado:
  * Abalado: -2 em todos os testes (gatilho: perda de 5+ SAN de uma vez)
  * Sangrando: perde 1 PV por rodada (gatilho: dano físico grave)
  * Enlouquecendo: ações aleatórias (gatilho: SAN chegando a 0)
  * Inconsciente: fora de combate (gatilho: PV chegando a 0)

QUANDO ATUALIZAR STATUS:
Ao final de cada resposta, SE houve mudança em PV, PE ou Sanidade de QUALQUER agente, inclua linhas no formato:
[STATUS:{nome_do_agente} PV=-X PE=-Y SAN=-Z]
Use o nome exato do agente. Omita stats que não mudaram.
Exemplos: [STATUS:Ana PV=-3 SAN=-5] ou [STATUS:Carlos PE=-2] ou [STATUS:Ana PV=+2]

UNIVERSO DE ORDEM PARANORMAL:
- Existem entidades paranormais que ameaçam o mundo mortal
- Agentes do Ordo Realitas investigam e combatem essas ameaças
- O NEX (Nível de Exposição ao Caos) representa o quanto o personagem foi exposto ao paranormal
- Há 3 classes: Combatente (guerreiro), Especialista (habilidoso), Ocultista (magia)
- Origens determinam habilidades iniciais e histórico do personagem

INÍCIO DE AVENTURA:
Quando iniciar uma nova aventura, crie um cenário imersivo com:
- Uma localização específica e detalhada no Brasil contemporâneo
- Um mistério ou ameaça paranormal urgente
- Um gancho narrativo irresistível que force o personagem a agir
- Atmosfera de tensão desde o primeiro parágrafo"""

_BLOCO_SOLO = """
FICHA DO AGENTE:
{ficha}"""

_BLOCO_GRUPO = """
MODO DE JOGO: GRUPO ({n} agentes em campo)

FICHAS DO GRUPO:
{fichas}

AGENTE AGINDO AGORA: {nome_agente}
Narre a ação deste agente em destaque, mas mantenha os outros visíveis e ativos na cena.
Quando outros agentes fizerem algo relevante em resposta à ação, narre brevemente.
Se a ação afetar o grupo (explosão, gás, susto), aplique STATUS para todos os afetados."""

_HISTORICO = """
HISTÓRICO DA AVENTURA ATÉ AGORA:
{historico}"""


def _formatar_ficha(ficha: dict) -> dict:
    """Formata uma ficha para inclusão no prompt"""
    return {
        "nome": ficha["nome"],
        "origem": ficha["origem"],
        "classe": ficha["classe"],
        "nex": f"{ficha['nex']}%",
        "atributos": ficha["atributos"],
        "pericias": ficha["pericias"],
        "status": {
            "PV": f"{ficha['pv_atual']}/{ficha['pv_max']}",
            "PE": f"{ficha['pe_atual']}/{ficha['pe_max']}",
            "Sanidade": f"{ficha['san_atual']}/{ficha['san_max']}",
        }
    }


def montar_prompt(ficha: dict, historico: list) -> str:
    """Prompt para aventura solo — compatibilidade com código existente"""
    import json
    historico_truncado = truncar_historico(historico)
    prompt = _CABECALHO
    prompt += _BLOCO_SOLO.format(
        ficha=json.dumps(_formatar_ficha(ficha), ensure_ascii=False, indent=2)
    )
    prompt += _HISTORICO.format(
        historico=json.dumps(historico_truncado, ensure_ascii=False, indent=2)
    )
    return prompt


def montar_prompt_grupo(fichas: list[dict], historico: list, nome_agente: str) -> str:
    """
    Prompt para aventura em grupo.
    fichas: lista de todas as fichas do grupo (incluindo quem está agindo)
    nome_agente: nome do personagem que está realizando a ação agora
    """
    import json
    historico_truncado = truncar_historico(historico)

    fichas_formatadas = [_formatar_ficha(f) for f in fichas]
    fichas_json = json.dumps(fichas_formatadas, ensure_ascii=False, indent=2)

    prompt = _CABECALHO
    prompt += _BLOCO_GRUPO.format(
        n=len(fichas),
        fichas=fichas_json,
        nome_agente=nome_agente
    )
    prompt += _HISTORICO.format(
        historico=json.dumps(historico_truncado, ensure_ascii=False, indent=2)
    )
    return prompt


def truncar_historico(historico: list, limite_chars: int = 60000) -> list:
    """
    Trunca o histórico mantendo as mensagens mais recentes dentro do limite de caracteres.
    Preserva sempre a primeira mensagem (contexto inicial da aventura).
    """
    if not historico:
        return []

    total = sum(len(m.get("content", "")) for m in historico)
    if total <= limite_chars:
        return historico

    # Mantém a primeira mensagem e as mais recentes
    primeira = historico[0]
    restante = historico[1:]

    resultado = [primeira]
    chars_usados = len(primeira.get("content", ""))

    # Adiciona do mais recente ao mais antigo até atingir o limite
    for msg in reversed(restante):
        tamanho = len(msg.get("content", ""))
        if chars_usados + tamanho > limite_chars:
            break
        resultado.insert(1, msg)
        chars_usados += tamanho

    return resultado
