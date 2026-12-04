# -*- coding: utf-8 -*-
"""
Miliorini Modas — Sistema de Gestão e Estoque
Python + SQLite (SQL puro) + Flask
"""
import os
import json
import csv
import io
from functools import wraps
from datetime import datetime

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    jsonify,
    send_file,
    abort,
)

import database as db

app = Flask(__name__)
app.secret_key = os.environ.get(
    "MILIORINI_SECRET", "miliorini-modas-chave-secreta-altere-em-producao"
)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = 60 * 60 * 12  # 12 horas


@app.context_processor
def inject_globals():
    from datetime import datetime as _dt

    return {
        "agora": _dt.now().strftime("%d/%m/%Y %H:%M"),
    }


# ---------- helpers ----------
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)

    return decorated


def fmt_brl(valor):
    try:
        return f"R$ {float(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (TypeError, ValueError):
        return "R$ 0,00"


app.jinja_env.filters["brl"] = fmt_brl


def cfg():
    return db.get_config()


# ---------- AUTH ----------
@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))

    erro = None
    if request.method == "POST":
        usuario = (request.form.get("usuario") or "").strip().lower()
        senha = request.form.get("senha") or ""
        user = db.autenticar(usuario, senha)
        if user:
            session.clear()
            session["user_id"] = user["id"]
            session["usuario"] = user["usuario"]
            session["nome"] = user["nome"]
            session.permanent = True
            nxt = request.args.get("next") or url_for("dashboard")
            if not nxt.startswith("/"):
                nxt = url_for("dashboard")
            return redirect(nxt)
        erro = "Usuário ou senha incorretos"

    return render_template("login.html", erro=erro, config=cfg())


@app.route("/logout")
def logout():
    session.clear()
    flash("Sessão encerrada.", "info")
    return redirect(url_for("login"))


# ---------- DASHBOARD ----------
@app.route("/")
@login_required
def dashboard():
    kpis = db.kpis_dashboard()
    labels, values = db.vendas_ultimos_7_dias()
    cat_labels, cat_values = db.estoque_por_categoria()
    return render_template(
        "dashboard.html",
        config=cfg(),
        kpis=kpis,
        chart_labels=json.dumps(labels, ensure_ascii=False),
        chart_values=json.dumps(values),
        cat_labels=json.dumps(cat_labels, ensure_ascii=False),
        cat_values=json.dumps(cat_values),
        ultimas=db.ultimas_vendas(),
        alertas=db.alertas_estoque(),
        page="dashboard",
    )


# ---------- ESTOQUE ----------
@app.route("/estoque")
@login_required
def estoque():
    busca = request.args.get("q", "").strip()
    categoria = request.args.get("categoria", "").strip()
    produtos = db.listar_produtos(busca, categoria)
    cats = db.categorias_produtos()
    return render_template(
        "estoque.html",
        config=cfg(),
        produtos=produtos,
        categorias=cats,
        busca=busca,
        categoria=categoria,
        page="estoque",
    )


@app.route("/estoque/novo", methods=["GET", "POST"])
@login_required
def produto_novo():
    if request.method == "POST":
        try:
            dados = {
                "nome": request.form["nome"].strip(),
                "sku": request.form["sku"].strip(),
                "categoria": request.form.get("categoria") or "Outros",
                "tamanho": request.form.get("tamanho") or "",
                "cor": request.form.get("cor") or "",
                "custo": request.form.get("custo") or 0,
                "preco": request.form["preco"],
                "estoque": request.form.get("estoque") or 0,
                "minimo": request.form.get("minimo") or 3,
            }
            if not dados["nome"] or not dados["sku"]:
                flash("Nome e SKU são obrigatórios.", "error")
                return redirect(url_for("produto_novo"))
            db.criar_produto(dados)
            flash("Produto cadastrado com sucesso.", "ok")
            return redirect(url_for("estoque"))
        except Exception as e:
            flash(f"Erro ao cadastrar: {e}", "error")
            return redirect(url_for("produto_novo"))
    return render_template(
        "produto_form.html", config=cfg(), produto=None, page="estoque"
    )


@app.route("/estoque/<int:pid>/editar", methods=["GET", "POST"])
@login_required
def produto_editar(pid):
    produto = db.get_produto(pid)
    if not produto:
        flash("Produto não encontrado.", "error")
        return redirect(url_for("estoque"))
    if request.method == "POST":
        try:
            dados = {
                "nome": request.form["nome"].strip(),
                "sku": request.form["sku"].strip(),
                "categoria": request.form.get("categoria") or "Outros",
                "tamanho": request.form.get("tamanho") or "",
                "cor": request.form.get("cor") or "",
                "custo": request.form.get("custo") or 0,
                "preco": request.form["preco"],
                "estoque": request.form.get("estoque") or 0,
                "minimo": request.form.get("minimo") or 3,
            }
            db.atualizar_produto(pid, dados)
            flash("Produto atualizado.", "ok")
            return redirect(url_for("estoque"))
        except Exception as e:
            flash(f"Erro ao atualizar: {e}", "error")
    return render_template(
        "produto_form.html", config=cfg(), produto=produto, page="estoque"
    )


@app.route("/estoque/<int:pid>/excluir", methods=["POST"])
@login_required
def produto_excluir(pid):
    if db.excluir_produto(pid):
        flash("Produto excluído.", "ok")
    else:
        flash("Produto não encontrado.", "error")
    return redirect(url_for("estoque"))


@app.route("/estoque/<int:pid>/ajuste", methods=["GET", "POST"])
@login_required
def produto_ajuste(pid):
    produto = db.get_produto(pid)
    if not produto:
        flash("Produto não encontrado.", "error")
        return redirect(url_for("estoque"))
    if request.method == "POST":
        tipo = request.form.get("tipo") or "entrada"
        qtd = request.form.get("qtd") or 0
        motivo = (request.form.get("motivo") or "").strip()
        ok, msg = db.ajustar_estoque(pid, tipo, qtd, motivo)
        flash(msg, "ok" if ok else "error")
        return redirect(url_for("estoque"))
    return render_template(
        "ajuste_form.html", config=cfg(), produto=produto, page="estoque"
    )


# ---------- VENDAS ----------
@app.route("/vendas")
@login_required
def vendas():
    return render_template(
        "vendas.html", config=cfg(), vendas=db.listar_vendas(), page="vendas"
    )


@app.route("/vendas/nova", methods=["GET", "POST"])
@login_required
def venda_nova():
    produtos = [p for p in db.listar_produtos() if p["estoque"] > 0]
    if request.method == "POST":
        try:
            cliente = (request.form.get("cliente") or "").strip()
            pagamento = request.form.get("pagamento") or "Dinheiro"
            ids = request.form.getlist("produto_id[]")
            qtds = request.form.getlist("qtd[]")
            precos = request.form.getlist("preco[]")
            itens = []
            for i in range(len(ids)):
                if not ids[i]:
                    continue
                itens.append(
                    {
                        "produto_id": int(ids[i]),
                        "qtd": int(qtds[i] or 0),
                        "preco": float(precos[i] or 0),
                    }
                )
            if not itens:
                flash("Adicione pelo menos um item.", "error")
                return redirect(url_for("venda_nova"))
            ok, result = db.criar_venda(cliente, pagamento, itens)
            if ok:
                flash(f"Venda {result['codigo']} registrada com sucesso!", "ok")
                return redirect(url_for("venda_detalhe", vid=result["id"]))
            flash(result, "error")
        except Exception as e:
            flash(f"Erro: {e}", "error")
        return redirect(url_for("venda_nova"))
    return render_template(
        "venda_form.html", config=cfg(), produtos=produtos, page="vendas"
    )


@app.route("/vendas/<int:vid>")
@login_required
def venda_detalhe(vid):
    venda = db.get_venda(vid)
    if not venda:
        flash("Venda não encontrada.", "error")
        return redirect(url_for("vendas"))
    return render_template(
        "venda_detalhe.html", config=cfg(), venda=venda, page="vendas"
    )


@app.route("/vendas/<int:vid>/cupom")
@login_required
def venda_cupom(vid):
    venda = db.get_venda(vid)
    if not venda:
        abort(404)
    return render_template("cupom.html", config=cfg(), venda=venda)


# ---------- ENTRADAS ----------
@app.route("/entradas")
@login_required
def entradas():
    return render_template(
        "entradas.html",
        config=cfg(),
        entradas=db.listar_entradas(),
        page="entradas",
    )


@app.route("/entradas/nova", methods=["GET", "POST"])
@login_required
def entrada_nova():
    produtos = db.listar_produtos()
    if request.method == "POST":
        try:
            fornecedor = (request.form.get("fornecedor") or "").strip()
            ids = request.form.getlist("produto_id[]")
            qtds = request.form.getlist("qtd[]")
            custos = request.form.getlist("custo[]")
            itens = []
            for i in range(len(ids)):
                if not ids[i]:
                    continue
                itens.append(
                    {
                        "produto_id": int(ids[i]),
                        "qtd": int(qtds[i] or 0),
                        "custo": float(custos[i] or 0),
                    }
                )
            if not itens:
                flash("Adicione pelo menos um item.", "error")
                return redirect(url_for("entrada_nova"))
            ok, result = db.criar_entrada(fornecedor, itens)
            if ok:
                flash(f"Entrada {result['codigo']} registrada!", "ok")
                return redirect(url_for("entrada_detalhe", eid=result["id"]))
            flash(result, "error")
        except Exception as e:
            flash(f"Erro: {e}", "error")
        return redirect(url_for("entrada_nova"))
    return render_template(
        "entrada_form.html", config=cfg(), produtos=produtos, page="entradas"
    )


@app.route("/entradas/<int:eid>")
@login_required
def entrada_detalhe(eid):
    entrada = db.get_entrada(eid)
    if not entrada:
        flash("Entrada não encontrada.", "error")
        return redirect(url_for("entradas"))
    return render_template(
        "entrada_detalhe.html", config=cfg(), entrada=entrada, page="entradas"
    )


# ---------- HISTÓRICO ----------
@app.route("/historico")
@login_required
def historico():
    tipo = request.args.get("tipo", "").strip()
    data = request.args.get("data", "").strip()
    return render_template(
        "historico.html",
        config=cfg(),
        movimentos=db.listar_historico(tipo, data),
        tipo=tipo,
        data=data,
        page="historico",
    )


# ---------- RELATÓRIOS ----------
@app.route("/relatorios")
@login_required
def relatorios():
    rel = db.relatorio_mes()
    return render_template(
        "relatorios.html",
        config=cfg(),
        rel=rel,
        pag_labels=json.dumps([p["pagamento"] for p in rel["pagamentos"]], ensure_ascii=False),
        pag_values=json.dumps([p["total"] for p in rel["pagamentos"]]),
        page="relatorios",
    )


@app.route("/relatorios/csv")
@login_required
def relatorios_csv():
    rel = db.relatorio_mes()
    vendas = db.listar_vendas()
    mes = datetime.now().strftime("%Y-%m")
    output = io.StringIO()
    w = csv.writer(output, delimiter=";")
    w.writerow(["Relatório Miliorini Modas"])
    w.writerow(["Exportado em", datetime.now().strftime("%d/%m/%Y %H:%M")])
    w.writerow([])
    w.writerow(["INDICADORES DO MÊS"])
    w.writerow(["Faturamento", rel["total_mes"]])
    w.writerow(["Qtd vendas", rel["qtd_vendas"]])
    w.writerow(["Ticket médio", f"{rel['ticket_medio']:.2f}"])
    w.writerow(["Margem %", f"{rel['margem']:.1f}"])
    w.writerow(["Valor estoque", f"{rel['valor_estoque']:.2f}"])
    w.writerow([])
    w.writerow(["TOP PRODUTOS"])
    w.writerow(["Produto", "Qtd"])
    for t in rel["top_produtos"]:
        w.writerow([t["nome"], t["qtd"]])
    w.writerow([])
    w.writerow(["VENDAS"])
    w.writerow(["Código", "Data", "Cliente", "Pagamento", "Total"])
    for v in vendas:
        if (v.get("data") or "")[:7] == mes:
            w.writerow(
                [v["codigo"], v["data"], v["cliente"], v["pagamento"], v["total"]]
            )
    output.seek(0)
    return send_file(
        io.BytesIO(output.getvalue().encode("utf-8-sig")),
        mimetype="text/csv",
        as_attachment=True,
        download_name=f"relatorio-miliorini-{datetime.now().strftime('%Y-%m-%d')}.csv",
    )


# ---------- BACKUP ----------
@app.route("/backup")
@login_required
def backup():
    return render_template("backup.html", config=cfg(), page="backup")


@app.route("/backup/json")
@login_required
def backup_json():
    data = db.dump_backup()
    buf = io.BytesIO(
        json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    )
    return send_file(
        buf,
        mimetype="application/json",
        as_attachment=True,
        download_name=f"miliorini-backup-{datetime.now().strftime('%Y-%m-%d')}.json",
    )


@app.route("/backup/csv/<tipo>")
@login_required
def backup_csv(tipo):
    output = io.StringIO()
    w = csv.writer(output, delimiter=";")
    if tipo == "produtos":
        w.writerow(
            ["Nome", "SKU", "Categoria", "Tamanho", "Cor", "Custo", "Preço", "Estoque", "Mínimo"]
        )
        for p in db.listar_produtos():
            w.writerow(
                [
                    p["nome"],
                    p["sku"],
                    p["categoria"],
                    p["tamanho"],
                    p["cor"],
                    p["custo"],
                    p["preco"],
                    p["estoque"],
                    p["minimo"],
                ]
            )
        nome = "produtos-estoque.csv"
    elif tipo == "vendas":
        w.writerow(["Código", "Data", "Cliente", "Pagamento", "Total"])
        for v in db.listar_vendas():
            w.writerow(
                [v["codigo"], v["data"], v["cliente"], v["pagamento"], v["total"]]
            )
        nome = "vendas.csv"
    elif tipo == "entradas":
        w.writerow(["Código", "Data", "Fornecedor", "Total"])
        for e in db.listar_entradas():
            w.writerow([e["codigo"], e["data"], e["fornecedor"], e["total"]])
        nome = "entradas.csv"
    elif tipo == "historico":
        w.writerow(["Data", "Tipo", "Descrição", "Produto", "Qtd", "Valor"])
        for h in db.listar_historico():
            w.writerow(
                [
                    h["data"],
                    h["tipo"],
                    h["descricao"],
                    h["produto_nome"] or "",
                    h["qtd"],
                    h["valor"],
                ]
            )
        nome = "historico.csv"
    else:
        abort(404)
    output.seek(0)
    return send_file(
        io.BytesIO(output.getvalue().encode("utf-8-sig")),
        mimetype="text/csv",
        as_attachment=True,
        download_name=nome,
    )


# ---------- CONFIG / AJUDA ----------
@app.route("/config", methods=["GET", "POST"])
@login_required
def configuracoes():
    if request.method == "POST":
        acao = request.form.get("acao")
        if acao == "identidade":
            nome = request.form.get("nome_loja") or "Miliorini"
            sub = request.form.get("subtitulo") or "Modas"
            logo = request.form.get("logo") or ""
            db.set_config(nome, sub, logo)
            flash("Identidade salva.", "ok")
        elif acao == "senha":
            ok, msg = db.alterar_senha(
                session["user_id"],
                request.form.get("senha_atual") or "",
                request.form.get("senha_nova") or "",
            )
            flash(msg, "ok" if ok else "error")
        return redirect(url_for("configuracoes"))
    return render_template(
        "config.html", config=cfg(), page="config"
    )


@app.route("/ajuda")
@login_required
def ajuda():
    return render_template("ajuda.html", config=cfg(), page="ajuda")


# ---------- START ----------
if __name__ == "__main__":
    db.init_db()
    print("=" * 50)
    print("  Miliorini Modas — Sistema de Gestão")
    print("  Acesse: http://127.0.0.1:5000")
    print("  Login: admin / admin123")
    print("=" * 50)
    app.run(host="127.0.0.1", port=5000, debug=False)
