"""
Módulo de banco de dados — gerencia conexão SQLite e todas as operações de persistência
"""
import aiosqlite
import json
from typing import Optional

DB_PATH = "database.db"


async def inicializar_banco():
    """Cria as tabelas do banco de dados se não existirem"""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS personagens (
                discord_user_id TEXT PRIMARY KEY,
                nome TEXT NOT NULL,
                origem TEXT NOT NULL,
                classe TEXT NOT NULL,
                trilha TEXT DEFAULT '',
                nex INTEGER DEFAULT 5,
                atributos TEXT NOT NULL,
                pericias TEXT NOT NULL,
                pv_max INTEGER NOT NULL,
                pv_atual INTEGER NOT NULL,
                pe_max INTEGER NOT NULL,
                pe_atual INTEGER NOT NULL,
                san_max INTEGER NOT NULL,
                san_atual INTEGER NOT NULL,
                habilidades TEXT DEFAULT '[]',
                poderes TEXT DEFAULT '[]',
                inventario TEXT DEFAULT '[]'
            )
        """)

        # Migração: adiciona coluna trilha se não existir (compatibilidade com banco antigo)
        try:
            await db.execute("ALTER TABLE personagens ADD COLUMN trilha TEXT DEFAULT ''")
        except Exception:
            pass  # Coluna já existe

        # Migração: adiciona coluna poderes se não existir (para armazenar poderes de combatente)
        try:
            await db.execute("ALTER TABLE personagens ADD COLUMN poderes TEXT DEFAULT '[]'")
        except Exception:
            pass  # Coluna já existe

        await db.execute("""
            CREATE TABLE IF NOT EXISTS aventuras (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                discord_user_id TEXT NOT NULL,
                titulo TEXT NOT NULL,
                historico TEXT DEFAULT '[]',
                status TEXT DEFAULT 'ativa'
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS configuracoes (
                guild_id TEXT PRIMARY KEY,
                canal_id TEXT NOT NULL
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS aventura_membros (
                aventura_id INTEGER NOT NULL,
                discord_user_id TEXT NOT NULL,
                papel TEXT DEFAULT 'membro',
                PRIMARY KEY (aventura_id, discord_user_id)
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS inimigos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                aventura_id INTEGER NOT NULL,
                nome TEXT NOT NULL,
                pv_max INTEGER NOT NULL,
                pv_atual INTEGER NOT NULL,
                descricao TEXT DEFAULT '',
                derrotado INTEGER DEFAULT 0
            )
        """)

        await db.commit()


# ─── PERSONAGENS ─────────────────────────────────────────────────────────────

async def salvar_personagem(user_id: str, dados: dict):
    """Salva ou atualiza a ficha de personagem de um usuário"""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO personagens
                (discord_user_id, nome, origem, classe, trilha, nex, atributos, pericias,
                 pv_max, pv_atual, pe_max, pe_atual, san_max, san_atual, habilidades, poderes, inventario)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(discord_user_id) DO UPDATE SET
                nome=excluded.nome, origem=excluded.origem, classe=excluded.classe,
                trilha=excluded.trilha, nex=excluded.nex,
                atributos=excluded.atributos, pericias=excluded.pericias,
                pv_max=excluded.pv_max, pv_atual=excluded.pv_atual,
                pe_max=excluded.pe_max, pe_atual=excluded.pe_atual,
                san_max=excluded.san_max, san_atual=excluded.san_atual,
                habilidades=excluded.habilidades, poderes=excluded.poderes, inventario=excluded.inventario
        """, (
            user_id,
            dados["nome"],
            dados["origem"],
            dados["classe"],
            dados.get("trilha", ""),
            dados.get("nex", 5),
            json.dumps(dados["atributos"], ensure_ascii=False),
            json.dumps(dados["pericias"], ensure_ascii=False),
            dados["pv_max"],
            dados["pv_atual"],
            dados["pe_max"],
            dados["pe_atual"],
            dados["san_max"],
            dados["san_atual"],
            json.dumps(dados.get("habilidades", []), ensure_ascii=False),
            json.dumps(dados.get("poderes", []), ensure_ascii=False),
            json.dumps(dados.get("inventario", []), ensure_ascii=False),
        ))
        await db.commit()


async def obter_personagem(user_id: str) -> Optional[dict]:
    """Retorna a ficha de um personagem ou None se não existir"""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM personagens WHERE discord_user_id = ?", (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                return None
            dados = dict(row)
            dados["atributos"] = json.loads(dados["atributos"])
            dados["pericias"] = json.loads(dados["pericias"])
            dados["habilidades"] = json.loads(dados["habilidades"])
            dados["poderes"] = json.loads(dados.get("poderes", "[]"))
            dados["inventario"] = json.loads(dados["inventario"])
            dados["trilha"] = dados.get("trilha", "") or ""
            return dados


async def subir_nex_base(user_id: str, nex_novo: int, pv_ganho: int, pe_ganho: int, san_ganho: int) -> bool:
    """
    Aplica apenas os ganhos automáticos de NEX (PV, PE, SAN).
    Escolhas (poderes, trilha, atributos) são tratadas separadamente.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT pv_max, pv_atual, pe_max, pe_atual, san_max, san_atual FROM personagens WHERE discord_user_id = ?",
            (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                return False
            pv_max, pv_atual, pe_max, pe_atual, san_max, san_atual = row

        novo_pv_max = pv_max + pv_ganho
        novo_pe_max = pe_max + pe_ganho
        novo_san_max = san_max + san_ganho

        # Escala os valores atuais proporcionalmente
        novo_pv_atual = min(novo_pv_max,  pv_atual + pv_ganho)
        novo_pe_atual = min(novo_pe_max,  pe_atual + pe_ganho)
        novo_san_atual = min(novo_san_max, san_atual + san_ganho)

        await db.execute(
            """UPDATE personagens SET
                nex = ?,
                pv_max = ?, pv_atual = ?,
                pe_max = ?, pe_atual = ?,
                san_max = ?, san_atual = ?
               WHERE discord_user_id = ?""",
            (nex_novo, novo_pv_max, novo_pv_atual, novo_pe_max, novo_pe_atual,
             novo_san_max, novo_san_atual, user_id)
        )
        await db.commit()
        return True


async def subir_nex_personagem(user_id: str, ganhos: dict) -> bool:
    """
    Compatibilidade com código antigo — usa subir_nex_base internamente.
    ganhos = {nex_novo, pv_ganho, pe_ganho, san_ganho, habilidade_nova}
    """
    ok = await subir_nex_base(
        user_id,
        ganhos["nex_novo"],
        ganhos["pv_ganho"],
        ganhos["pe_ganho"],
        ganhos["san_ganho"],
    )
    if ok and ganhos.get("habilidade_nova"):
        await adicionar_habilidade(user_id, ganhos["habilidade_nova"])
    return ok


async def definir_trilha(user_id: str, trilha: str) -> bool:
    """Define a trilha do personagem"""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE personagens SET trilha = ? WHERE discord_user_id = ?",
            (trilha, user_id)
        )
        await db.commit()
        return True


async def adicionar_habilidade(user_id: str, habilidade: str) -> bool:
    """Adiciona uma habilidade à lista do personagem (evita duplicatas não repetíveis)"""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT habilidades FROM personagens WHERE discord_user_id = ?", (
                user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                return False
            habilidades = json.loads(row[0])

        if habilidade not in habilidades:
            habilidades.append(habilidade)
            await db.execute(
                "UPDATE personagens SET habilidades = ? WHERE discord_user_id = ?",
                (json.dumps(habilidades, ensure_ascii=False), user_id)
            )
            await db.commit()
        return True


async def atualizar_atributos(user_id: str, atributos: dict) -> bool:
    """Atualiza os atributos do personagem"""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE personagens SET atributos = ? WHERE discord_user_id = ?",
            (json.dumps(atributos, ensure_ascii=False), user_id)
        )
        await db.commit()
        return True


async def adicionar_item_inventario(user_id: str, item: str) -> list:
    """Adiciona um item ao inventário do personagem. Retorna o inventário atualizado."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT inventario FROM personagens WHERE discord_user_id = ?", (
                user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                return []
            inventario = json.loads(row[0])

        inventario.append(item)
        await db.execute(
            "UPDATE personagens SET inventario = ? WHERE discord_user_id = ?",
            (json.dumps(inventario, ensure_ascii=False), user_id)
        )
        await db.commit()
        return inventario


async def remover_item_inventario(user_id: str, item: str) -> tuple[bool, list]:
    """
    Remove a primeira ocorrência do item do inventário.
    Retorna (removido, inventario_atualizado).
    """
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT inventario FROM personagens WHERE discord_user_id = ?", (
                user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                return False, []
            inventario = json.loads(row[0])

        idx = next(
            (i for i, it in enumerate(inventario)
             if it.lower() == item.lower()), None
        )
        if idx is None:
            return False, inventario

        inventario.pop(idx)
        await db.execute(
            "UPDATE personagens SET inventario = ? WHERE discord_user_id = ?",
            (json.dumps(inventario, ensure_ascii=False), user_id)
        )
        await db.commit()
        return True, inventario


async def atualizar_status_personagem(user_id: str, pv: int, pe: int, san: int):
    """Atualiza PV, PE e Sanidade do personagem"""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            UPDATE personagens SET pv_atual = ?, pe_atual = ?, san_atual = ?
            WHERE discord_user_id = ?
        """, (pv, pe, san, user_id))
        await db.commit()


# ─── AVENTURAS ───────────────────────────────────────────────────────────────

async def criar_aventura(user_id: str, titulo: str) -> int:
    """Cria uma nova aventura, registra o líder como membro e retorna o ID"""
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("""
            INSERT INTO aventuras (discord_user_id, titulo, historico, status)
            VALUES (?, ?, '[]', 'ativa')
        """, (user_id, titulo))
        aventura_id = cursor.lastrowid
        await db.execute(
            "INSERT OR IGNORE INTO aventura_membros (aventura_id, discord_user_id, papel) VALUES (?, ?, 'lider')",
            (aventura_id, user_id)
        )
        await db.commit()
        return aventura_id


async def obter_aventura_ativa(user_id: str) -> Optional[dict]:
    """Retorna a aventura ativa do usuário ou None"""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT * FROM aventuras
            WHERE discord_user_id = ? AND status IN ('ativa', 'pausada')
            ORDER BY id DESC LIMIT 1
        """, (user_id,)) as cursor:
            row = await cursor.fetchone()
            if not row:
                return None
            dados = dict(row)
            dados["historico"] = json.loads(dados["historico"])
            return dados


async def adicionar_mensagem_historico(aventura_id: int, role: str, conteudo: str):
    """Adiciona uma mensagem ao histórico da aventura"""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT historico FROM aventuras WHERE id = ?", (aventura_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                return
            historico = json.loads(row[0])

        historico.append({"role": role, "content": conteudo})

        await db.execute(
            "UPDATE aventuras SET historico = ? WHERE id = ?",
            (json.dumps(historico, ensure_ascii=False), aventura_id)
        )
        await db.commit()


async def encerrar_aventura(aventura_id: int):
    """Marca a aventura como concluída"""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE aventuras SET status = 'concluida' WHERE id = ?",
            (aventura_id,)
        )
        await db.commit()


async def pausar_aventura(aventura_id: int):
    """Pausa a aventura atual"""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE aventuras SET status = 'pausada' WHERE id = ?",
            (aventura_id,)
        )
        await db.commit()


async def reativar_aventura(aventura_id: int):
    """Reativa uma aventura pausada"""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE aventuras SET status = 'ativa' WHERE id = ?",
            (aventura_id,)
        )
        await db.commit()


# ─── MEMBROS DE AVENTURA ─────────────────────────────────────────────────────

async def adicionar_membro_aventura(aventura_id: int, user_id: str) -> bool:
    """Adiciona um jogador como membro de uma aventura."""
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                "INSERT INTO aventura_membros (aventura_id, discord_user_id, papel) VALUES (?, ?, 'membro')",
                (aventura_id, user_id)
            )
            await db.commit()
            return True
        except Exception:
            return False


async def remover_membro_aventura(aventura_id: int, user_id: str):
    """Remove um membro de uma aventura"""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "DELETE FROM aventura_membros WHERE aventura_id = ? AND discord_user_id = ?",
            (aventura_id, user_id)
        )
        await db.commit()


async def remover_todos_membros_aventura(aventura_id: int):
    """Remove todos os membros de uma aventura"""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "DELETE FROM aventura_membros WHERE aventura_id = ?",
            (aventura_id,)
        )
        await db.commit()


async def obter_membros_aventura(aventura_id: int) -> list[dict]:
    """Retorna todos os membros de uma aventura"""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT discord_user_id, papel FROM aventura_membros WHERE aventura_id = ?",
            (aventura_id,)
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def obter_aventura_como_membro(user_id: str) -> Optional[dict]:
    """Retorna a aventura ativa em que o usuário está como membro convidado"""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT a.* FROM aventuras a
            JOIN aventura_membros am ON a.id = am.aventura_id
            WHERE am.discord_user_id = ?
              AND a.status IN ('ativa', 'pausada')
              AND a.discord_user_id != ?
            ORDER BY a.id DESC LIMIT 1
        """, (user_id, user_id)) as cursor:
            row = await cursor.fetchone()
            if not row:
                return None
            dados = dict(row)
            dados["historico"] = json.loads(dados["historico"])
            return dados


async def contar_membros_aventura(aventura_id: int) -> int:
    """Retorna a quantidade de membros ativos na aventura"""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM aventura_membros WHERE aventura_id = ?",
            (aventura_id,)
        ) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0


# ─── INIMIGOS ─────────────────────────────────────────────────────────────────

async def registrar_inimigo(aventura_id: int, nome: str, pv: int, descricao: str = "") -> int:
    """Registra um novo inimigo no combate e retorna seu ID"""
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("""
            INSERT INTO inimigos (aventura_id, nome, pv_max, pv_atual, descricao, derrotado)
            VALUES (?, ?, ?, ?, ?, 0)
        """, (aventura_id, nome, pv, pv, descricao))
        await db.commit()
        return cursor.lastrowid


async def listar_inimigos_ativos(aventura_id: int) -> list[dict]:
    """Lista todos os inimigos vivos da aventura atual"""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT * FROM inimigos
            WHERE aventura_id = ? AND derrotado = 0
            ORDER BY id ASC
        """, (aventura_id,)) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def listar_todos_inimigos(aventura_id: int) -> list[dict]:
    """Lista todos os inimigos da aventura"""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM inimigos WHERE aventura_id = ? ORDER BY id ASC",
            (aventura_id,)
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


# ─── PODERES DE COMBATENTE ───────────────────────────────────────────────────

async def adicionar_poder(user_id: str, poder: str) -> bool:
    """Adiciona um poder à lista do personagem (evita duplicatas)"""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT poderes FROM personagens WHERE discord_user_id = ?", (
                user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                return False
            poderes = json.loads(row[0] or "[]")

        if poder not in poderes:
            poderes.append(poder)
            await db.execute(
                "UPDATE personagens SET poderes = ? WHERE discord_user_id = ?",
                (json.dumps(poderes, ensure_ascii=False), user_id)
            )
            await db.commit()
        return True


async def obter_poderes(user_id: str) -> list[str]:
    """Obtém a lista de poderes do personagem"""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT poderes FROM personagens WHERE discord_user_id = ?", (
                user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                return []
            return json.loads(row[0] or "[]")


async def obter_inimigo(inimigo_id: int) -> Optional[dict]:
    """Retorna um inimigo pelo ID"""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM inimigos WHERE id = ?", (inimigo_id,)
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def aplicar_dano_inimigo(inimigo_id: int, dano: int) -> dict:
    """Aplica dano a um inimigo. Se PV chegar a 0, marca como derrotado."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM inimigos WHERE id = ?", (inimigo_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                return {}
            inimigo = dict(row)

        novo_pv = max(0, inimigo["pv_atual"] - dano)
        derrotado = 1 if novo_pv <= 0 else 0

        await db.execute(
            "UPDATE inimigos SET pv_atual = ?, derrotado = ? WHERE id = ?",
            (novo_pv, derrotado, inimigo_id)
        )
        await db.commit()
        inimigo["pv_atual"] = novo_pv
        inimigo["derrotado"] = derrotado
        return inimigo


async def curar_inimigo(inimigo_id: int, cura: int) -> dict:
    """Cura um inimigo. Retorna estado atualizado."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM inimigos WHERE id = ?", (inimigo_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                return {}
            inimigo = dict(row)

        novo_pv = min(inimigo["pv_max"], inimigo["pv_atual"] + cura)
        await db.execute(
            "UPDATE inimigos SET pv_atual = ?, derrotado = 0 WHERE id = ?",
            (novo_pv, inimigo_id)
        )
        await db.commit()
        inimigo["pv_atual"] = novo_pv
        return inimigo


async def remover_inimigos_aventura(aventura_id: int):
    """Remove todos os inimigos de uma aventura"""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "DELETE FROM inimigos WHERE aventura_id = ?", (aventura_id,)
        )
        await db.commit()


# ─── CONFIGURAÇÕES ────────────────────────────────────────────────────────────

async def salvar_configuracao_canal(guild_id: str, canal_id: str):
    """Salva o canal permitido para um servidor"""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO configuracoes (guild_id, canal_id)
            VALUES (?, ?)
            ON CONFLICT(guild_id) DO UPDATE SET canal_id = excluded.canal_id
        """, (guild_id, canal_id))
        await db.commit()


async def obter_canal_configurado(guild_id: str) -> Optional[str]:
    """Retorna o ID do canal configurado para o servidor, ou None"""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT canal_id FROM configuracoes WHERE guild_id = ?", (
                guild_id,)
        ) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else None
