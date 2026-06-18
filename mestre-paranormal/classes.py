"""
Dados estáticos das classes de Ordem Paranormal RPG v1.3
Combatente, Especialista e Ocultista — trilhas, poderes e tabelas de progressão
"""

# ─── COMBATENTE ───────────────────────────────────────────────────────────────

COMBATENTE = {
    "descricao": "Treinado para lutar com todo tipo de armas, enfrenta os perigos de frente.",
    "stats_base": {
        "pv_base": 20,   # + Vigor
        "pe_base": 2,    # + Presença
        "san_base": 12,
        "pv_por_nex": 4,
        "pe_por_nex": 2,
        "san_por_nex": 3,
    },
    # Habilidade especial escalonável
    "ataque_especial": {
        5:  {"pe": 2, "bonus": "+5"},
        25: {"pe": 3, "bonus": "+10"},
        55: {"pe": 4, "bonus": "+15"},
        85: {"pe": 5, "bonus": "+20"},
    },
    # Tabela completa de progressão
    "tabela_nex": {
        5:  ["ataque_especial"],
        10: ["habilidade_trilha"],
        15: ["poder"],
        20: ["aumento_atributo"],
        25: ["ataque_especial"],
        30: ["poder"],
        35: ["grau_treinamento"],
        40: ["habilidade_trilha"],
        45: ["poder"],
        50: ["aumento_atributo", "versatilidade"],
        55: ["ataque_especial"],
        60: ["poder"],
        65: ["habilidade_trilha"],
        70: ["grau_treinamento"],
        75: ["poder"],
        80: ["aumento_atributo"],
        85: ["ataque_especial"],
        90: ["poder"],
        95: ["aumento_atributo"],
        99: ["habilidade_trilha"],
    },
    "poderes": {
        "Armamento Pesado": {
            "descricao": "Você recebe proficiência com armas pesadas.",
            "prerequisito": "Força 2",
        },
        "Artista Marcial": {
            "descricao": "Ataques desarmados causam 1d6 de dano letal e são ágeis. NEX 35%: 1d8. NEX 70%: 1d10.",
            "prerequisito": None,
        },
        "Ataque de Oportunidade": {
            "descricao": "Quando um ser sair de espaço adjacente, gaste 1 reação e 1 PE para atacar.",
            "prerequisito": None,
        },
        "Combater com Duas Armas": {
            "descricao": "Com duas armas (uma leve), faça dois ataques com -O em todos os testes de ataque.",
            "prerequisito": "Agilidade 3, treinado em Luta ou Pontaria",
        },
        "Combate Defensivo": {
            "descricao": "Ao agredir, sofre -O nos ataques mas recebe +5 na Defesa até o próximo turno.",
            "prerequisito": "Intelecto 2",
        },
        "Golpe Demolidor": {
            "descricao": "Ao quebrar ou atacar objeto, gaste 1 PE para causar dois dados extras de dano.",
            "prerequisito": "Força 2, treinado em Luta",
        },
        "Golpe Pesado": {
            "descricao": "Armas corpo a corpo causam mais um dado do mesmo tipo.",
            "prerequisito": None,
        },
        "Incansável": {
            "descricao": "Uma vez por cena, gaste 2 PE para uma ação de investigação extra (Força ou Agilidade).",
            "prerequisito": None,
        },
        "Presteza Atlética": {
            "descricao": "Gaste 1 PE para usar Força/Agilidade em testes de facilitar investigação; aliado ganha +O.",
            "prerequisito": None,
        },
        "Proteção Pesada": {
            "descricao": "Você recebe proficiência com proteções pesadas.",
            "prerequisito": "NEX 30%",
        },
        "Reflexos Defensivos": {
            "descricao": "Recebe +2 em Defesa e em testes de resistência.",
            "prerequisito": "Agilidade 2",
        },
        "Saque Rápido": {
            "descricao": "Saque/guarde itens como ação livre. Recarregue arma de fogo como ação livre 1x/rodada.",
            "prerequisito": "Treinado em Iniciativa",
        },
        "Segurar o Gatilho": {
            "descricao": "Ao acertar com arma de fogo, faça ataque extra pagando 2 PE por ataque já realizado.",
            "prerequisito": "NEX 60%",
        },
        "Sentido Tático": {
            "descricao": "Gaste ação de movimento e 2 PE para analisar ambiente: bônus em Defesa igual ao Intelecto.",
            "prerequisito": "Intelecto 2, treinado em Percepção e Tática",
        },
        "Tanque de Guerra": {
            "descricao": "Com proteção pesada, Defesa e resistência a dano da proteção aumentam +2.",
            "prerequisito": "Proteção Pesada",
        },
        "Tiro Certeiro": {
            "descricao": "Soma Agilidade no dano com armas de disparo e ignora penalidade de combate corpo a corpo.",
            "prerequisito": "Treinado em Pontaria",
        },
        "Tiro de Cobertura": {
            "descricao": "Gaste ação padrão e 1 PE: teste de Pontaria vs Vontade. Se vencer, alvo não pode se mover e sofre -5 em ataques.",
            "prerequisito": None,
        },
        "Transcender": {
            "descricao": "Escolha um poder paranormal. Você o recebe, mas não ganha Sanidade neste NEX.",
            "prerequisito": None,
            "repetivel": True,
        },
        "Treinamento em Perícia": {
            "descricao": "Escolha 2 perícias e torne-se treinado. NEX 35%: pode virar veterano. NEX 70%: expert.",
            "prerequisito": None,
            "repetivel": True,
        },
    },
    "trilhas": {
        "Aniquilador": {
            "descricao": "Especialista em abater alvos com eficiência. Sua arma favorita é sua melhor aliada.",
            "poderes": {
                10: ("A Favorita", "Escolha uma arma favorita. Sua categoria é reduzida em I."),
                40: ("Técnica Secreta", "Categoria da favorita reduzida em II. Gaste 2 PE em um ataque para: Amplo (acerta alvo adjacente) ou Destruidor (+1 multiplicador crítico). +2 PE por efeito adicional."),
                65: ("Técnica Sublime", "Adiciona efeitos à Técnica Secreta: Letal (+2 margem de ameaça, pode escolher 2x para +5) e Perfurante (ignora 5 de resistência a dano)."),
                99: ("Máquina de Matar", "Arma favorita: categoria reduzida em III, +2 margem de ameaça, dano aumenta em um dado."),
            },
        },
        "Comandante de Campo": {
            "descricao": "Lidera e coordena aliados em combate, extraindo o máximo de cada situação.",
            "poderes": {
                10: ("Inspirar Confiança", "Gaste 1 reação e 2 PE para fazer um aliado em alcance curto rolar novamente um teste recém realizado."),
                40: ("Estrategista", "Gaste ação padrão e 1 PE por aliado (até Int aliados) em alcance curto: eles ganham ação de movimento extra no próximo turno."),
                65: ("Brecha na Guarda", "1x/rodada: quando aliado causar dano, gaste reação e 2 PE para você ou aliado fazer ataque adicional. Alcance de habilidades aumenta para médio."),
                99: ("Oficial Comandante", "Gaste ação padrão e 5 PE: cada aliado visível em alcance médio ganha ação padrão adicional no próximo turno."),
            },
        },
        "Guerreiro": {
            "descricao": "Transformou o corpo em arma. Golpes corpo a corpo tão poderosos quanto uma bala.",
            "poderes": {
                10: ("Técnica Letal", "+2 na margem de ameaça com todos os ataques corpo a corpo."),
                40: ("Revidar", "Ao bloquear um ataque, gaste reação e 2 PE para atacar corpo a corpo o agressor."),
                65: ("Força Opressora", "Ao acertar ataque corpo a corpo, gaste 1 PE para manobra derrubar/empurrar grátis. Empurrar: +5 por 10 de dano. Derrubar: 1 PE extra para atacar o alvo caído."),
                99: ("Potência Máxima", "Ao usar Ataque Especial com armas corpo a corpo, todos os bônus numéricos são dobrados."),
            },
        },
        "Operações Especiais": {
            "descricao": "Combatente calculado e otimizado. Antevê movimentos inimigos e se posiciona com inteligência.",
            "poderes": {
                10: ("Iniciativa Aprimorada", "+5 em Iniciativa e uma ação de movimento adicional na primeira rodada de combate."),
                40: ("Ataque Extra", "1x/rodada: ao fazer um ataque, gaste 2 PE para fazer um ataque adicional."),
                65: ("Surto de Adrenalina", "1x/rodada: gaste 5 PE para realizar uma ação padrão ou de movimento adicional."),
                99: ("Sempre Alerta", "Você recebe uma ação padrão adicional no início de cada cena de combate."),
            },
        },
        "Tropa de Choque": {
            "descricao": "Duro na queda. Corpo praticamente inquebrável. Se coloca entre os aliados e o perigo.",
            "poderes": {
                10: ("Casca Grossa", "+1 PV para cada 5% de NEX. Ao bloquear, soma Vigor na resistência a dano."),
                40: ("Cai Dentro", "Quando oponente em alcance curto ataca aliado, gaste reação e 1 PE: Vontade DT Vig ou o oponente ataca você."),
                65: ("Duro de Matar", "Ao sofrer dano não paranormal, gaste reação e 2 PE para reduzir à metade. NEX 85%: funciona com paranormal."),
                99: ("Inquebrável", "Enquanto machucado: +5 Defesa e resistência 5 a dano. Enquanto morrendo: não fica indefeso e ainda age."),
            },
        },
    },
}

# ─── ESPECIALISTA ─────────────────────────────────────────────────────────────

ESPECIALISTA = {
    "descricao": "Confia em esperteza, conhecimento técnico e raciocínio rápido para resolver problemas.",
    "stats_base": {
        "pv_base": 16,
        "pe_base": 3,
        "san_base": 16,
        "pv_por_nex": 3,
        "pe_por_nex": 3,
        "san_por_nex": 4,
    },
    "perito": {
        5:  {"pe": 2, "dado": "1d6"},
        25: {"pe": 3, "dado": "1d8"},
        55: {"pe": 4, "dado": "1d10"},
        85: {"pe": 5, "dado": "1d12"},
    },
    "tabela_nex": {
        5:  ["ecletico", "perito"],
        10: ["habilidade_trilha"],
        15: ["poder"],
        20: ["aumento_atributo"],
        25: ["perito"],
        30: ["poder"],
        35: ["grau_treinamento"],
        40: ["engenhosidade_veterano", "habilidade_trilha"],
        45: ["poder"],
        50: ["aumento_atributo", "versatilidade"],
        55: ["perito"],
        60: ["poder"],
        65: ["habilidade_trilha"],
        70: ["grau_treinamento"],
        75: ["engenhosidade_expert", "poder"],
        80: ["aumento_atributo"],
        85: ["perito"],
        90: ["poder"],
        95: ["aumento_atributo"],
        99: ["habilidade_trilha"],
    },
    "poderes": {
        "Artista Marcial": {
            "descricao": "Ataques desarmados causam 1d6 de dano letal e são ágeis. NEX 35%: 1d8. NEX 70%: 1d10.",
            "prerequisito": None,
        },
        "Balística Avançada": {
            "descricao": "Proficiência com armas táticas de fogo e +2 em rolagens de dano com armas de fogo.",
            "prerequisito": None,
        },
        "Conhecimento Aplicado": {
            "descricao": "Gaste 2 PE para mudar o atributo-base de uma perícia (exceto Luta/Pontaria) para Intelecto.",
            "prerequisito": "Intelecto 2",
        },
        "Hacker": {
            "descricao": "+5 em Tecnologia para invadir sistemas. Tempo de hacking reduzido para ação completa.",
            "prerequisito": "Treinado em Tecnologia",
        },
        "Mãos Rápidas": {
            "descricao": "Ao fazer teste de Crime, pague 1 PE para fazê-lo como ação livre.",
            "prerequisito": "Agilidade 3, treinado em Crime",
        },
        "Mochila de Utilidades": {
            "descricao": "Um item à escolha (exceto armas) conta como categoria abaixo e ocupa 1 espaço a menos.",
            "prerequisito": None,
        },
        "Movimento Tático": {
            "descricao": "Gaste 1 PE para ignorar penalidade de terreno difícil e escalada até o final do turno.",
            "prerequisito": "Treinado em Atletismo",
        },
        "Na Trilha Certa": {
            "descricao": "Ao achar pista, gaste 1 PE para +O no próximo teste. Bônus e custos são cumulativos.",
            "prerequisito": None,
        },
        "Nerd": {
            "descricao": "1x/cena: gaste 2 PE e teste de Atualidades DT 20. Se passar, recebe informação útil para a cena.",
            "prerequisito": None,
        },
        "Ninja Urbano": {
            "descricao": "Proficiência com armas táticas corpo a corpo e de disparo (exceto fogo). +2 no dano dessas armas.",
            "prerequisito": None,
        },
        "Pensamento Ágil": {
            "descricao": "1x/rodada em cena de investigação: gaste 2 PE para uma ação de procurar pistas adicional.",
            "prerequisito": None,
        },
        "Perito em Explosivos": {
            "descricao": "Soma Intelecto à DT dos seus explosivos. Pode excluir até Int alvos da explosão.",
            "prerequisito": None,
        },
        "Primeira Impressão": {
            "descricao": "+OO no primeiro teste de Diplomacia, Enganação, Intimidação ou Intuição por cena.",
            "prerequisito": None,
        },
        "Transcender": {
            "descricao": "Escolha um poder paranormal. Você o recebe, mas não ganha Sanidade neste NEX.",
            "prerequisito": None,
            "repetivel": True,
        },
        "Treinamento em Perícia": {
            "descricao": "Escolha 2 perícias e torne-se treinado. NEX 35%: pode virar veterano. NEX 70%: expert.",
            "prerequisito": None,
            "repetivel": True,
        },
    },
    "trilhas": {
        "Atirador de Elite": {
            "descricao": "Um tiro, uma morte. Perito em neutralizar ameaças à distância com precisão cirúrgica.",
            "poderes": {
                10: ("Mira de Elite", "Proficiência com armas de fogo de balas longas. Soma Intelecto no dano dessas armas."),
                40: ("Disparo Letal", "Ao mirar, gaste 1 PE para +2 na margem de ameaça do próximo ataque até o fim do turno."),
                65: ("Disparo Impactante", "Ao atacar com arma de fogo, gaste 2 PE para fazer manobra (derrubar/desarmar/empurrar/quebrar) em vez de dano."),
                99: ("Atirar para Matar", "Ao fazer acerto crítico com arma de fogo, causa dano máximo sem rolar dados."),
            },
        },
        "Infiltrador": {
            "descricao": "Perito em infiltração e neutralização furtiva. Supera qualquer barreira de defesa.",
            "poderes": {
                10: ("Ataque Furtivo", "1x/rodada: ao acertar alvo desprevenido ou flanqueado, gaste 1 PE para +1d6 de dano. NEX 40%: +2d6. NEX 65%: +3d6. NEX 99%: +4d6."),
                40: ("Gatuno", "+5 em Atletismo e Crime. Pode se mover à velocidade normal ao se esconder."),
                65: ("Assassinar", "Gaste ação de movimento e 3 PE: próximo Ataque Furtivo tem dados extras dobrados. Se causar dano, alvo fica inconsciente ou morrendo (Fortitude DT Agi evita)."),
                99: ("Sombra Fugaz", "Gaste 3 PE para não sofrer penalidade -OOO em Furtividade após atacar ou agir chamativante."),
            },
        },
        "Médico de Campo": {
            "descricao": "Treinado em primeiros socorros e tratamento de emergência. Membro valioso em qualquer grupo.",
            "prerequisito_trilha": "Treinado em Medicina. Kit de medicina para usar as habilidades.",
            "poderes": {
                10: ("Paramédico", "Gaste ação padrão e 2 PE: cura 2d10 PV em si ou aliado adjacente. NEX 40%: +1d10 (+1PE). NEX 65%: +1d10 (+1PE). NEX 99%: +1d10 (+1PE)."),
                40: ("Equipe de Trauma", "Gaste ação padrão e 2 PE: remove uma condição negativa (exceto morrendo) de aliado adjacente."),
                65: ("Resgate", "1x/rodada: aproxime-se de aliado machucado como ação livre. Ao curar/remover condição: +5 Defesa para você e o aliado. Carregue personagens com metade dos espaços."),
                99: ("Reanimação", "1x/cena: gaste ação completa e 10 PE para reviver personagem morto na mesma cena (exceto morte por dano massivo)."),
            },
        },
        "Negociador": {
            "descricao": "Diplomata habilidoso. Influencia pessoas com lábia ou intimidação onde armas não resolvem.",
            "poderes": {
                10: ("Eloquência", "Gaste ação completa e 1 PE por alvo em alcance curto: teste de Diplomacia/Enganação/Intimidação vs Vontade. Se vencer, alvo fica fascinado enquanto se concentrar."),
                40: ("Discurso Motivador", "Gaste ação padrão e 4 PE: você e aliados em alcance curto ganham +O em testes de perícia até fim da cena. NEX 65%: 8 PE para +OO."),
                65: ("Eu Conheço um Cara", "1x/missão: ative sua rede de contatos para pedir um favor (trocar equipamento, local de descanso ou resgate)."),
                99: ("Truque de Mestre", "Gaste 5 PE para simular qualquer habilidade que viu um aliado usar na cena (ignorando pré-requisitos, mas pagando todos os custos)."),
            },
        },
        "Técnico": {
            "descricao": "Perito em manutenção e improviso de equipamentos. Sabota itens inimigos com facilidade.",
            "poderes": {
                10: ("Inventário Otimizado", "Soma Intelecto à Força para calcular capacidade de carga."),
                40: ("Remendão", "Gaste ação completa e 1 PE: remove condição quebrado de equipamento adjacente até fim da cena. Equipamentos gerais têm categoria reduzida em I para você."),
                65: ("Improvisar", "Gaste ação completa e 2 PE (+2 PE/categoria): cria versão funcional de qualquer equipamento geral. Torna-se inútil ao fim da cena."),
                99: ("Preparado para Tudo", "Gaste ação de movimento e 3 PE/categoria: lembre que colocou qualquer item (exceto armas) na bolsa!"),
            },
        },
    },
}

# ─── OCULTISTA ────────────────────────────────────────────────────────────────

OCULTISTA = {
    "descricao": "Domina rituais paranormais e se conecta ao Outro Lado para combatê-lo.",
    "stats_base": {
        "pv_base": 12,
        "pe_base": 4,
        "san_base": 20,
        "pv_por_nex": 2,
        "pe_por_nex": 4,
        "san_por_nex": 5,
    },
    "rituais_por_nex": {
        5:  1,   # 1º círculo
        25: 2,   # 2º círculo
        55: 3,   # 3º círculo
        85: 4,   # 4º círculo
    },
    "tabela_nex": {
        5:  ["escolhido_outro_lado_1"],
        10: ["habilidade_trilha"],
        15: ["poder"],
        20: ["aumento_atributo"],
        25: ["escolhido_outro_lado_2"],
        30: ["poder"],
        35: ["grau_treinamento"],
        40: ["habilidade_trilha"],
        45: ["poder"],
        50: ["aumento_atributo", "versatilidade"],
        55: ["escolhido_outro_lado_3"],
        60: ["poder"],
        65: ["habilidade_trilha"],
        70: ["grau_treinamento"],
        75: ["poder"],
        80: ["aumento_atributo"],
        85: ["escolhido_outro_lado_4"],
        90: ["poder"],
        95: ["aumento_atributo"],
        99: ["habilidade_trilha"],
    },
    "poderes": {
        "Camuflar Ocultismo": {
            "descricao": "Esconda símbolos como ação livre. Gaste +2 PE ao lançar ritual para conjurá-lo sem componentes/gestos (DT 25 Ocultismo para perceber).",
            "prerequisito": None,
        },
        "Criar Selo": {
            "descricao": "Fabrique selos paranormais de rituais conhecidos durante interlúdio (custo = PE do ritual). Máx. Presença selos simultâneos.",
            "prerequisito": None,
        },
        "Envolto em Mistério": {
            "descricao": "+5 em Enganação e Intimidação contra pessoas não treinadas em Ocultismo.",
            "prerequisito": None,
        },
        "Especialista em Elemento": {
            "descricao": "Escolha um elemento. DT para resistir aos seus rituais desse elemento aumenta +2.",
            "prerequisito": None,
            "repetivel": True,
        },
        "Ferramentas Paranormais": {
            "descricao": "Reduz categoria de item paranormal em I. Ativa itens paranormais sem pagar PE.",
            "prerequisito": None,
        },
        "Fluxo de Poder": {
            "descricao": "Mantenha dois efeitos sustentados de rituais com apenas uma ação livre (paga PE de cada separado).",
            "prerequisito": "NEX 60%",
        },
        "Guiado pelo Paranormal": {
            "descricao": "1x/cena: gaste 2 PE para uma ação de investigação adicional.",
            "prerequisito": None,
        },
        "Identificação Paranormal": {
            "descricao": "+10 em testes de Ocultismo para identificar criaturas, objetos ou rituais.",
            "prerequisito": None,
        },
        "Improvisar Componentes": {
            "descricao": "1x/cena: ação completa e teste Investigação DT 15 para encontrar componentes ritualísticos de um elemento.",
            "prerequisito": None,
        },
        "Intuição Paranormal": {
            "descricao": "Ao facilitar investigação, some Intelecto ou Presença no teste (à sua escolha).",
            "prerequisito": None,
        },
        "Mestre em Elemento": {
            "descricao": "Escolha um elemento. Custo de rituais desse elemento -1 PE.",
            "prerequisito": "Especialista no Elemento escolhido, NEX 45%",
        },
        "Ritual Potente": {
            "descricao": "Some Intelecto nas rolagens de dano ou efeitos de cura dos seus rituais.",
            "prerequisito": "Intelecto 2",
        },
        "Ritual Predileto": {
            "descricao": "Escolha um ritual: custo -1 PE. Acumula com outras reduções.",
            "prerequisito": None,
            "repetivel": True,
        },
        "Tatuagem Ritualística": {
            "descricao": "Símbolos na pele reduzem -1 PE o custo de rituais de alcance pessoal que têm você como alvo.",
            "prerequisito": None,
        },
        "Transcender": {
            "descricao": "Escolha um poder paranormal. Você o recebe, mas não ganha Sanidade neste NEX.",
            "prerequisito": None,
            "repetivel": True,
        },
        "Treinamento em Perícia": {
            "descricao": "Escolha 2 perícias e torne-se treinado. NEX 35%: pode virar veterano. NEX 70%: expert.",
            "prerequisito": None,
            "repetivel": True,
        },
    },
    "trilhas": {
        "Conduíte": {
            "descricao": "Domina conjuração de rituais: aumenta alcance, velocidade e pode interferir com rituais inimigos.",
            "poderes": {
                10: ("Ampliar Ritual", "Gaste +2 PE ao lançar ritual para aumentar alcance um passo (curto→médio→longo→extremo) ou dobrar área."),
                40: ("Acelerar Ritual", "1x/rodada: aumente custo do ritual em 4 PE para conjurá-lo como ação livre."),
                65: ("Anular Ritual", "Ao ser alvo de ritual, gaste PE igual ao custo dele e faça teste oposto de Ocultismo para anular completamente."),
                99: ("Canalizar o Medo", "Você aprende o ritual Canalizar o Medo."),
            },
        },
        "Flagelador": {
            "descricao": "Usa a dor como catalisador paranormal. Transforma sofrimento em poder para rituais.",
            "poderes": {
                10: ("Poder do Flagelo", "Ao conjurar ritual, gaste 2 PV por cada PE necessário. PV gastos assim só se recuperam com descanso."),
                40: ("Abraçar a Dor", "Ao sofrer dano não paranormal, gaste reação e 2 PE para reduzir à metade."),
                65: ("Absorver Agonia", "Ao reduzir inimigos a 0 PV com ritual, receba PE temporários iguais ao círculo do ritual."),
                99: ("Medo Tangível", "Você aprende o ritual Medo Tangível."),
            },
        },
        "Graduado": {
            "descricao": "Conjurador versátil e poderoso. Conhece mais rituais e os torna mais difíceis de resistir.",
            "poderes": {
                10: ("Saber Ampliado", "Aprenda 1 ritual de 1º círculo. Ao ganhar acesso a novo círculo, aprenda um ritual adicional daquele círculo."),
                40: ("Grimório Ritualístico", "Crie um grimório: armazene Int rituais (1º/2º círculo). Ao ganhar novo círculo, inclua um ritual. Conjurar do grimório: ação completa para folhear primeiro."),
                65: ("Rituais Eficientes", "DT para resistir a todos os seus rituais aumenta +5."),
                99: ("Conhecendo o Medo", "Você aprende o ritual Conhecendo o Medo."),
            },
        },
        "Intuitivo": {
            "descricao": "Mente preparada para resistir ao Outro Lado. Foco e vontade expandem capacidades paranormais.",
            "poderes": {
                10: ("Mente Sã", "Resistência paranormal +5 (bônus em testes de resistência contra efeitos paranormais)."),
                40: ("Presença Poderosa", "Adicione sua Presença ao limite de PE por turno, apenas para conjurar rituais."),
                65: ("Inabalável", "Resistência a dano mental e paranormal 10. Se passar em teste de Vontade para reduzir dano paranormal à metade, não sofre dano algum."),
                99: ("Presença do Medo", "Você aprende o ritual Presença do Medo."),
            },
        },
        "Lâmina Paranormal": {
            "descricao": "Mescla conjuração com combate corpo a corpo. Usa o paranormal como arma.",
            "poderes": {
                10: ("Lâmina Maldita", "Aprende ritual Amaldiçoar Arma. Se já conhece: +1 PE para reduzir conjuração para movimento. Pode usar Ocultismo em testes de ataque com a arma amaldiçoada."),
                40: ("Gladiador Paranormal", "Ao acertar ataque corpo a corpo: receba 2 PE temporários (máx. seu limite de PE/cena). Somem ao fim da cena."),
                65: ("Conjuração Marcial", "1x/rodada: ao lançar ritual com ação padrão, gaste 2 PE para fazer ataque corpo a corpo como ação livre."),
                99: ("Lâmina do Medo", "Você aprende o ritual Lâmina do Medo."),
            },
        },
    },
}

# ─── MAPA GERAL ──────────────────────────────────────────────────────────────

CLASSES = {
    "Combatente": COMBATENTE,
    "Especialista": ESPECIALISTA,
    "Ocultista": OCULTISTA,
}


def obter_classe(nome: str) -> dict:
    """Retorna os dados de uma classe pelo nome"""
    return CLASSES.get(nome, {})


def calcular_stats_base(classe: str, vigor: int = 0, presenca: int = 0) -> dict:
    """Calcula PV, PE e SAN iniciais com base na classe e atributos"""
    dados = CLASSES.get(classe, {})
    stats = dados.get("stats_base", {})
    return {
        "pv": stats["pv_base"] + vigor,
        "pe": stats["pe_base"] + presenca,
        "san": stats["san_base"],
    }


def calcular_ganhos_nex(classe: str) -> dict:
    """Retorna os ganhos de PV, PE e SAN por nível de NEX"""
    dados = CLASSES.get(classe, {})
    stats = dados.get("stats_base", {})
    return {
        "pv": stats["pv_por_nex"],
        "pe": stats["pe_por_nex"],
        "san": stats["san_por_nex"],
    }


def obter_habilidades_nex(classe: str, nex: int) -> list:
    """Retorna o que o personagem ganha no NEX especificado"""
    dados = CLASSES.get(classe, {})
    tabela = dados.get("tabela_nex", {})
    return tabela.get(nex, [])


def obter_trilhas(classe: str) -> dict:
    """Retorna as trilhas disponíveis para uma classe"""
    dados = CLASSES.get(classe, {})
    return dados.get("trilhas", {})


def obter_poder_trilha(classe: str, trilha: str, nex: int) -> tuple[str, str] | None:
    """Retorna (nome, descricao) do poder de trilha para o NEX especificado, ou None"""
    dados = CLASSES.get(classe, {})
    trilhas = dados.get("trilhas", {})
    trilha_dados = trilhas.get(trilha, {})
    poderes = trilha_dados.get("poderes", {})
    return poderes.get(nex)


def obter_poderes_disponiveis(classe: str, nex_atual: int) -> dict:
    """Retorna os poderes da classe disponíveis considerando o NEX atual"""
    dados = CLASSES.get(classe, {})
    todos = dados.get("poderes", {})
    disponiveis = {}
    for nome, info in todos.items():
        prereq = info.get("prerequisito", "")
        # Filtragem básica por NEX no pré-requisito
        bloqueado = False
        if prereq and "NEX" in prereq:
            import re
            match = re.search(r"NEX (\d+)%", prereq)
            if match and int(match.group(1)) > nex_atual:
                bloqueado = True
        if not bloqueado:
            disponiveis[nome] = info
    return disponiveis


def resumo_habilidades_para_gemini(ficha: dict) -> list[str]:
    """
    Retorna lista compacta de habilidades para incluir no prompt do Gemini.
    Inclui trilha, poderes ativos e habilidades especiais escaláveis.
    """
    classe = ficha.get("classe", "")
    nex = ficha.get("nex", 5)
    habilidades = ficha.get("habilidades", [])
    trilha = ficha.get("trilha", "")

    resumo = []

    # Habilidade especial escalável
    if classe == "Combatente":
        dados = COMBATENTE["ataque_especial"]
        for nex_req, info in sorted(dados.items(), reverse=True):
            if nex >= nex_req:
                resumo.append(f"Ataque Especial ({info['bonus']}, {info['pe']} PE)")
                break
    elif classe == "Especialista":
        dados = ESPECIALISTA["perito"]
        for nex_req, info in sorted(dados.items(), reverse=True):
            if nex >= nex_req:
                resumo.append(f"Eclético (2 PE = treinado em qualquer perícia)")
                resumo.append(f"Perito ({info['dado']}, {info['pe']} PE)")
                break
    elif classe == "Ocultista":
        circulo = 1
        for nex_req, c in sorted(OCULTISTA["rituais_por_nex"].items(), reverse=True):
            if nex >= nex_req:
                circulo = c
                break
        resumo.append(f"Rituais até {circulo}º círculo")

    # Trilha ativa
    if trilha:
        dados_trilha = CLASSES.get(classe, {}).get("trilhas", {}).get(trilha, {})
        poderes_trilha = dados_trilha.get("poderes", {})
        for nex_req in sorted(poderes_trilha.keys()):
            if nex >= nex_req:
                nome_poder, _ = poderes_trilha[nex_req]
                resumo.append(f"[{trilha}] {nome_poder}")

    # Poderes escolhidos
    resumo.extend(habilidades)

    return resumo
