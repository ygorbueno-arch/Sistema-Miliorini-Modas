# -*- coding: utf-8 -*-
"""Camada de banco de dados SQL puro (SQLite) — Miliorini Modas."""
import sqlite3
import os
from contextlib import contextmanager
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash

_BASE = os.path.dirname(os.path.abspath(__file__))
_DATA_DIR = os.path.join(_BASE, "data")
os.makedirs(_DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(_DATA_DIR, "miliorini.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def db_cursor():
    conn = get_connection()
    try:
        cur = conn.cursor()
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Cria tabelas (SQL puro). Cada statement em conexão fresca para robustez no FS."""
    stmts = [
        """CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario TEXT NOT NULL UNIQUE,
            senha_hash TEXT NOT NULL,
            nome TEXT NOT NULL DEFAULT 'Admin',
            criado_em TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS config (
            chave TEXT PRIMARY KEY,
            valor TEXT)""",
        """CREATE TABLE IF NOT EXISTS produtos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            sku TEXT NOT NULL UNIQUE,
            categoria TEXT NOT NULL DEFAULT 'Outros',
            tamanho TEXT DEFAULT '',
            cor TEXT DEFAULT '',
            custo REAL NOT NULL DEFAULT 0,
            preco REAL NOT NULL DEFAULT 0,
            estoque INTEGER NOT NULL DEFAULT 0,
            minimo INTEGER NOT NULL DEFAULT 3,
            criado_em TEXT NOT NULL,
            atualizado_em TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS vendas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo TEXT NOT NULL UNIQUE,
            data TEXT NOT NULL,
            cliente TEXT NOT NULL DEFAULT 'Cliente Balcao',
            pagamento TEXT NOT NULL DEFAULT 'Dinheiro',
            total REAL NOT NULL DEFAULT 0)""",
        """CREATE TABLE IF NOT EXISTS venda_itens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            venda_id INTEGER NOT NULL,
            produto_id INTEGER,
            nome TEXT NOT NULL,
            qtd INTEGER NOT NULL,
            preco REAL NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS entradas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo TEXT NOT NULL UNIQUE,
            data TEXT NOT NULL,
            fornecedor TEXT NOT NULL DEFAULT '-',
            total REAL NOT NULL DEFAULT 0)""",
        """CREATE TABLE IF NOT EXISTS entrada_itens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entrada_id INTEGER NOT NULL,
            produto_id INTEGER,
            nome TEXT NOT NULL,
            qtd INTEGER NOT NULL,
            custo REAL NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS historico (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data TEXT NOT NULL,
            tipo TEXT NOT NULL,
            descricao TEXT NOT NULL,
            produto_id INTEGER,
            produto_nome TEXT,
            qtd INTEGER NOT NULL DEFAULT 0,
            valor REAL NOT NULL DEFAULT 0)""",
        "CREATE INDEX IF NOT EXISTS idx_produtos_sku ON produtos(sku)",
        "CREATE INDEX IF NOT EXISTS idx_produtos_categoria ON produtos(categoria)",
        "CREATE INDEX IF NOT EXISTS idx_vendas_data ON vendas(data)",
        "CREATE INDEX IF NOT EXISTS idx_historico_data ON historico(data)",
        "CREATE INDEX IF NOT EXISTS idx_historico_tipo ON historico(tipo)",
    ]
    for sql in stmts:
        conn = get_connection()
        try:
            conn.execute(sql)
            conn.commit()
        finally:
            conn.close()

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM usuarios WHERE usuario = ?", ("admin",))
        if not cur.fetchone():
            cur.execute(
                "INSERT INTO usuarios (usuario, senha_hash, nome, criado_em) VALUES (?, ?, ?, ?)",
                (
                    "admin",
                    generate_password_hash("admin123"),
                    "Administrador",
                    datetime.now().isoformat(timespec="seconds"),
                ),
            )
        for chave, valor in {
            "nome_loja": "Miliorini",
            "subtitulo": "Modas",
            "logo": "",
        }.items():
            cur.execute("SELECT valor FROM config WHERE chave = ?", (chave,))
            if not cur.fetchone():
                cur.execute(
                    "INSERT INTO config (chave, valor) VALUES (?, ?)", (chave, valor)
                )
        conn.commit()
    finally:
        conn.close()


# ---------- AUTH ----------
def autenticar(usuario, senha):
    with db_cursor() as cur:
        cur.execute(
            "SELECT id, usuario, senha_hash, nome FROM usuarios WHERE usuario = ?",
            (usuario.strip().lower(),),
        )
        row = cur.fetchone()
        if row and check_password_hash(row["senha_hash"], senha):
            return {"id": row["id"], "usuario": row["usuario"], "nome": row["nome"]}
    return None


def alterar_senha(usuario_id, senha_atual, senha_nova):
    with db_cursor() as cur:
        cur.execute("SELECT senha_hash FROM usuarios WHERE id = ?", (usuario_id,))
        row = cur.fetchone()
        if not row or not check_password_hash(row["senha_hash"], senha_atual):
            return False, "Senha atual incorreta"
        if len(senha_nova) < 4:
            return False, "Nova senha deve ter ao menos 4 caracteres"
        cur.execute(
            "UPDATE usuarios SET senha_hash = ? WHERE id = ?",
            (generate_password_hash(senha_nova), usuario_id),
        )
    return True, "Senha alterada com sucesso"


# ---------- CONFIG ----------
def get_config():
    with db_cursor() as cur:
        cur.execute("SELECT chave, valor FROM config")
        rows = cur.fetchall()
    cfg = {r["chave"]: r["valor"] for r in rows}
    return {
        "nome_loja": cfg.get("nome_loja") or "Miliorini",
        "subtitulo": cfg.get("subtitulo") or "Modas",
        "logo": cfg.get("logo") or "",
    }


def set_config(nome_loja, subtitulo, logo=None):
    with db_cursor() as cur:
        cur.execute(
            "INSERT OR REPLACE INTO config (chave, valor) VALUES ('nome_loja', ?)",
            (nome_loja.strip() or "Miliorini",),
        )
        cur.execute(
            "INSERT OR REPLACE INTO config (chave, valor) VALUES ('subtitulo', ?)",
            (subtitulo.strip() or "Modas",),
        )
        if logo is not None:
            cur.execute(
                "INSERT OR REPLACE INTO config (chave, valor) VALUES ('logo', ?)",
                (logo,),
            )


# ---------- PRODUTOS ----------
def listar_produtos(busca="", categoria=""):
    sql = "SELECT * FROM produtos WHERE 1=1"
    params = []
    if busca:
        sql += " AND (nome LIKE ? OR sku LIKE ? OR categoria LIKE ?)"
        q = f"%{busca}%"
        params.extend([q, q, q])
    if categoria:
        sql += " AND categoria = ?"
        params.append(categoria)
    sql += " ORDER BY nome"
    with db_cursor() as cur:
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]


def categorias_produtos():
    with db_cursor() as cur:
        cur.execute(
            "SELECT DISTINCT categoria FROM produtos ORDER BY categoria"
        )
        return [r["categoria"] for r in cur.fetchall()]


def get_produto(pid):
    with db_cursor() as cur:
        cur.execute("SELECT * FROM produtos WHERE id = ?", (pid,))
        row = cur.fetchone()
        return dict(row) if row else None


def criar_produto(dados):
    agora = datetime.now().isoformat(timespec="seconds")
    with db_cursor() as cur:
        cur.execute(
            """
            INSERT INTO produtos
            (nome, sku, categoria, tamanho, cor, custo, preco, estoque, minimo, criado_em, atualizado_em)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dados["nome"],
                dados["sku"].upper(),
                dados["categoria"],
                dados.get("tamanho") or "",
                dados.get("cor") or "",
                float(dados.get("custo") or 0),
                float(dados["preco"]),
                int(dados.get("estoque") or 0),
                int(dados.get("minimo") or 3),
                agora,
                agora,
            ),
        )
        pid = cur.lastrowid
        estoque = int(dados.get("estoque") or 0)
        if estoque > 0:
            cur.execute(
                """
                INSERT INTO historico (data, tipo, descricao, produto_id, produto_nome, qtd, valor)
                VALUES (?, 'entrada', 'Estoque inicial', ?, ?, ?, ?)
                """,
                (
                    agora,
                    pid,
                    dados["nome"],
                    estoque,
                    float(dados.get("custo") or 0) * estoque,
                ),
            )
    return pid


def atualizar_produto(pid, dados):
    agora = datetime.now().isoformat(timespec="seconds")
    with db_cursor() as cur:
        cur.execute("SELECT estoque, nome FROM produtos WHERE id = ?", (pid,))
        old = cur.fetchone()
        if not old:
            return False
        old_estoque = old["estoque"]
        novo_estoque = int(dados.get("estoque") or 0)
        cur.execute(
            """
            UPDATE produtos SET
                nome=?, sku=?, categoria=?, tamanho=?, cor=?,
                custo=?, preco=?, estoque=?, minimo=?, atualizado_em=?
            WHERE id=?
            """,
            (
                dados["nome"],
                dados["sku"].upper(),
                dados["categoria"],
                dados.get("tamanho") or "",
                dados.get("cor") or "",
                float(dados.get("custo") or 0),
                float(dados["preco"]),
                novo_estoque,
                int(dados.get("minimo") or 3),
                agora,
                pid,
            ),
        )
        if old_estoque != novo_estoque:
            cur.execute(
                """
                INSERT INTO historico (data, tipo, descricao, produto_id, produto_nome, qtd, valor)
                VALUES (?, 'ajuste', 'Ajuste manual de estoque', ?, ?, ?, 0)
                """,
                (agora, pid, dados["nome"], novo_estoque - old_estoque),
            )
    return True


def excluir_produto(pid):
    with db_cursor() as cur:
        cur.execute("DELETE FROM produtos WHERE id = ?", (pid,))
        return cur.rowcount > 0


def ajustar_estoque(pid, tipo, qtd, motivo=""):
    """tipo: entrada | saida | definir"""
    agora = datetime.now().isoformat(timespec="seconds")
    with db_cursor() as cur:
        cur.execute("SELECT estoque, nome FROM produtos WHERE id = ?", (pid,))
        row = cur.fetchone()
        if not row:
            return False, "Produto não encontrado"
        antigo = row["estoque"]
        nome = row["nome"]
        qtd = int(qtd)
        if tipo == "entrada":
            novo = antigo + qtd
            delta = qtd
            desc = "Entrada manual"
        elif tipo == "saida":
            if qtd > antigo:
                return False, "Saída maior que o estoque atual"
            novo = antigo - qtd
            delta = -qtd
            desc = "Saída manual"
        elif tipo == "definir":
            novo = max(0, qtd)
            delta = novo - antigo
            desc = "Inventário"
        else:
            return False, "Tipo inválido"
        if delta == 0:
            return False, "Nenhuma alteração no estoque"
        if motivo:
            desc = f"{desc} — {motivo}"
        cur.execute(
            "UPDATE produtos SET estoque = ?, atualizado_em = ? WHERE id = ?",
            (novo, agora, pid),
        )
        cur.execute(
            """
            INSERT INTO historico (data, tipo, descricao, produto_id, produto_nome, qtd, valor)
            VALUES (?, 'ajuste', ?, ?, ?, ?, 0)
            """,
            (agora, desc, pid, nome, delta),
        )
    return True, f"Estoque ajustado: {antigo} → {novo}"


# ---------- VENDAS ----------
def listar_vendas():
    with db_cursor() as cur:
        cur.execute("SELECT * FROM vendas ORDER BY data DESC, id DESC")
        return [dict(r) for r in cur.fetchall()]


def get_venda(vid):
    with db_cursor() as cur:
        cur.execute("SELECT * FROM vendas WHERE id = ?", (vid,))
        v = cur.fetchone()
        if not v:
            return None
        cur.execute(
            "SELECT * FROM venda_itens WHERE venda_id = ? ORDER BY id", (vid,)
        )
        itens = [dict(r) for r in cur.fetchall()]
        d = dict(v)
        d["itens"] = itens
        return d


def criar_venda(cliente, pagamento, itens):
    """itens: list of {produto_id, qtd, preco}"""
    agora = datetime.now().isoformat(timespec="seconds")
    with db_cursor() as cur:
        # valida estoque
        detalhe = []
        total = 0.0
        for item in itens:
            cur.execute(
                "SELECT id, nome, estoque FROM produtos WHERE id = ?",
                (item["produto_id"],),
            )
            p = cur.fetchone()
            if not p:
                return False, "Produto não encontrado"
            qtd = int(item["qtd"])
            if p["estoque"] < qtd:
                return False, f"Estoque insuficiente: {p['nome']}"
            preco = float(item["preco"])
            total += qtd * preco
            detalhe.append(
                {
                    "produto_id": p["id"],
                    "nome": p["nome"],
                    "qtd": qtd,
                    "preco": preco,
                }
            )

        cur.execute("SELECT COUNT(*) AS c FROM vendas")
        n = cur.fetchone()["c"]
        codigo = f"VD-{1000 + n + 1}"

        cur.execute(
            """
            INSERT INTO vendas (codigo, data, cliente, pagamento, total)
            VALUES (?, ?, ?, ?, ?)
            """,
            (codigo, agora, cliente or "Cliente Balcao", pagamento, total),
        )
        venda_id = cur.lastrowid

        for d in detalhe:
            cur.execute(
                """
                INSERT INTO venda_itens (venda_id, produto_id, nome, qtd, preco)
                VALUES (?, ?, ?, ?, ?)
                """,
                (venda_id, d["produto_id"], d["nome"], d["qtd"], d["preco"]),
            )
            cur.execute(
                "UPDATE produtos SET estoque = estoque - ?, atualizado_em = ? WHERE id = ?",
                (d["qtd"], agora, d["produto_id"]),
            )
            cur.execute(
                """
                INSERT INTO historico (data, tipo, descricao, produto_id, produto_nome, qtd, valor)
                VALUES (?, 'venda', ?, ?, ?, ?, ?)
                """,
                (
                    agora,
                    f"Venda {codigo}",
                    d["produto_id"],
                    d["nome"],
                    -d["qtd"],
                    d["qtd"] * d["preco"],
                ),
            )
    return True, {"id": venda_id, "codigo": codigo, "total": total}


# ---------- ENTRADAS ----------
def listar_entradas():
    with db_cursor() as cur:
        cur.execute("SELECT * FROM entradas ORDER BY data DESC, id DESC")
        return [dict(r) for r in cur.fetchall()]


def get_entrada(eid):
    with db_cursor() as cur:
        cur.execute("SELECT * FROM entradas WHERE id = ?", (eid,))
        e = cur.fetchone()
        if not e:
            return None
        cur.execute(
            "SELECT * FROM entrada_itens WHERE entrada_id = ? ORDER BY id", (eid,)
        )
        itens = [dict(r) for r in cur.fetchall()]
        d = dict(e)
        d["itens"] = itens
        return d


def criar_entrada(fornecedor, itens):
    """itens: list of {produto_id, qtd, custo}"""
    agora = datetime.now().isoformat(timespec="seconds")
    with db_cursor() as cur:
        detalhe = []
        total = 0.0
        for item in itens:
            cur.execute(
                "SELECT id, nome FROM produtos WHERE id = ?", (item["produto_id"],)
            )
            p = cur.fetchone()
            if not p:
                return False, "Produto não encontrado"
            qtd = int(item["qtd"])
            custo = float(item["custo"])
            total += qtd * custo
            detalhe.append(
                {
                    "produto_id": p["id"],
                    "nome": p["nome"],
                    "qtd": qtd,
                    "custo": custo,
                }
            )

        cur.execute("SELECT COUNT(*) AS c FROM entradas")
        n = cur.fetchone()["c"]
        codigo = f"EN-{1000 + n + 1}"

        cur.execute(
            """
            INSERT INTO entradas (codigo, data, fornecedor, total)
            VALUES (?, ?, ?, ?)
            """,
            (codigo, agora, fornecedor or "-", total),
        )
        entrada_id = cur.lastrowid

        for d in detalhe:
            cur.execute(
                """
                INSERT INTO entrada_itens (entrada_id, produto_id, nome, qtd, custo)
                VALUES (?, ?, ?, ?, ?)
                """,
                (entrada_id, d["produto_id"], d["nome"], d["qtd"], d["custo"]),
            )
            cur.execute(
                """
                UPDATE produtos
                SET estoque = estoque + ?,
                    custo = CASE WHEN ? > 0 THEN ? ELSE custo END,
                    atualizado_em = ?
                WHERE id = ?
                """,
                (d["qtd"], d["custo"], d["custo"], agora, d["produto_id"]),
            )
            cur.execute(
                """
                INSERT INTO historico (data, tipo, descricao, produto_id, produto_nome, qtd, valor)
                VALUES (?, 'entrada', ?, ?, ?, ?, ?)
                """,
                (
                    agora,
                    f"Entrada {codigo}",
                    d["produto_id"],
                    d["nome"],
                    d["qtd"],
                    d["qtd"] * d["custo"],
                ),
            )
    return True, {"id": entrada_id, "codigo": codigo, "total": total}


# ---------- HISTÓRICO ----------
def listar_historico(tipo="", data=""):
    sql = "SELECT * FROM historico WHERE 1=1"
    params = []
    if tipo:
        sql += " AND tipo = ?"
        params.append(tipo)
    if data:
        sql += " AND date(data) = date(?)"
        params.append(data)
    sql += " ORDER BY data DESC, id DESC LIMIT 500"
    with db_cursor() as cur:
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]


# ---------- DASHBOARD / RELATÓRIOS ----------
def kpis_dashboard():
    hoje = datetime.now().strftime("%Y-%m-%d")
    mes = datetime.now().strftime("%Y-%m")
    with db_cursor() as cur:
        cur.execute(
            "SELECT COALESCE(SUM(total),0) AS t, COUNT(*) AS c FROM vendas WHERE date(data)=date(?)",
            (hoje,),
        )
        vh = cur.fetchone()
        cur.execute(
            "SELECT COALESCE(SUM(total),0) AS t, COUNT(*) AS c FROM vendas WHERE strftime('%Y-%m', data)=?",
            (mes,),
        )
        vm = cur.fetchone()
        cur.execute("SELECT COALESCE(SUM(estoque),0) AS t, COUNT(*) AS c FROM produtos")
        est = cur.fetchone()
        cur.execute(
            "SELECT COUNT(*) AS c FROM produtos WHERE estoque <= minimo"
        )
        baixo = cur.fetchone()["c"]
    return {
        "vendas_hoje": vh["t"],
        "vendas_hoje_qtd": vh["c"],
        "faturamento_mes": vm["t"],
        "faturamento_mes_qtd": vm["c"],
        "total_itens": est["t"],
        "produtos_ativos": est["c"],
        "estoque_baixo": baixo,
    }


def vendas_ultimos_7_dias():
    labels = []
    values = []
    with db_cursor() as cur:
        for i in range(6, -1, -1):
            d = datetime.now() - timedelta(days=i)
            key = d.strftime("%Y-%m-%d")
            labels.append(d.strftime("%a %d").replace("Mon", "seg").replace("Tue", "ter")
                          .replace("Wed", "qua").replace("Thu", "qui").replace("Fri", "sex")
                          .replace("Sat", "sáb").replace("Sun", "dom"))
            cur.execute(
                "SELECT COALESCE(SUM(total),0) AS t FROM vendas WHERE date(data)=date(?)",
                (key,),
            )
            values.append(cur.fetchone()["t"])
    return labels, values


def estoque_por_categoria():
    with db_cursor() as cur:
        cur.execute(
            "SELECT categoria, SUM(estoque) AS qtd FROM produtos GROUP BY categoria ORDER BY categoria"
        )
        rows = cur.fetchall()
    return [r["categoria"] for r in rows], [r["qtd"] for r in rows]


def ultimas_vendas(limit=5):
    with db_cursor() as cur:
        cur.execute(
            "SELECT * FROM vendas ORDER BY data DESC, id DESC LIMIT ?", (limit,)
        )
        return [dict(r) for r in cur.fetchall()]


def alertas_estoque(limit=6):
    with db_cursor() as cur:
        cur.execute(
            "SELECT * FROM produtos WHERE estoque <= minimo ORDER BY estoque ASC LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in cur.fetchall()]


def relatorio_mes():
    mes = datetime.now().strftime("%Y-%m")
    with db_cursor() as cur:
        cur.execute(
            "SELECT COALESCE(SUM(total),0) AS t, COUNT(*) AS c FROM vendas WHERE strftime('%Y-%m', data)=?",
            (mes,),
        )
        vm = cur.fetchone()
        total_mes = vm["t"]
        qtd = vm["c"]
        ticket = (total_mes / qtd) if qtd else 0

        cur.execute(
            """
            SELECT COALESCE(SUM(vi.qtd * p.custo), 0) AS custo,
                   COALESCE(SUM(vi.qtd * vi.preco), 0) AS receita
            FROM venda_itens vi
            JOIN vendas v ON v.id = vi.venda_id
            LEFT JOIN produtos p ON p.id = vi.produto_id
            WHERE strftime('%Y-%m', v.data)=?
            """,
            (mes,),
        )
        m = cur.fetchone()
        receita = m["receita"] or 0
        custo = m["custo"] or 0
        margem = ((receita - custo) / receita * 100) if receita else 0

        cur.execute(
            "SELECT COALESCE(SUM(estoque * custo),0) AS v FROM produtos"
        )
        valor_estoque = cur.fetchone()["v"]

        cur.execute(
            """
            SELECT vi.nome, SUM(vi.qtd) AS qtd
            FROM venda_itens vi
            JOIN vendas v ON v.id = vi.venda_id
            WHERE strftime('%Y-%m', v.data)=?
            GROUP BY vi.nome
            ORDER BY qtd DESC
            LIMIT 5
            """,
            (mes,),
        )
        top = [dict(r) for r in cur.fetchall()]

        cur.execute(
            """
            SELECT pagamento, SUM(total) AS total
            FROM vendas
            WHERE strftime('%Y-%m', data)=?
            GROUP BY pagamento
            """,
            (mes,),
        )
        pagamentos = [dict(r) for r in cur.fetchall()]

    return {
        "ticket_medio": ticket,
        "margem": margem,
        "valor_estoque": valor_estoque,
        "top_produtos": top,
        "pagamentos": pagamentos,
        "total_mes": total_mes,
        "qtd_vendas": qtd,
    }


def dump_backup():
    """Exporta todos os dados em dict (para JSON)."""
    with db_cursor() as cur:
        data = {}
        for tabela in (
            "usuarios",
            "config",
            "produtos",
            "vendas",
            "venda_itens",
            "entradas",
            "entrada_itens",
            "historico",
        ):
            if tabela == "usuarios":
                cur.execute(
                    "SELECT id, usuario, nome, criado_em FROM usuarios"
                )
            else:
                cur.execute(f"SELECT * FROM {tabela}")
            data[tabela] = [dict(r) for r in cur.fetchall()]
    return {
        "versao": 5,
        "exportado_em": datetime.now().isoformat(timespec="seconds"),
        "loja": get_config().get("nome_loja", "Miliorini"),
        "dados": data,
    }
