from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path


BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))
DB_PATH = BASE / "precos_amazon.db"
HTML_DIR = BASE / "html_amazon"
PROFILE_DIR = BASE / "perfil_amazon"
DATA_JSON = ROOT / "work" / "dados_relatorios.json"
REPORT_BUILDER = ROOT / "work" / "gerar_relatorios_banco.mjs"
NODE = os.environ.get("NODE_BINARY") or shutil.which("node")


PRODUTOS = [
    ("47950", "7891033479504", "ZAAD EDP 95ML V6", "PERFUME", "ZAAD", 1, 297.42),
    ("58335", "7891033583355", "SOUL BATOM LÍQUIDO SEMI MATE MARROM 5ML", "MAQUIAGEM", "SOUL", 2, 31.84),
    ("58334", "7891033583348", "SOUL BATOM LÍQUIDO SEMI MATE PINK 5ML", "MAQUIAGEM", "SOUL", 2, 31.84),
    ("58333", "7891033583331", "SOUL BATOM LÍQUIDO SEMI MATE VERMELHO 5ML", "MAQUIAGEM", "SOUL", 2, 31.84),
    ("76756", "7891033767564", "MALBEC SABONETE EM BARRA 2X80G", "CORPO E BANHO", "MALBEC", 2, 54.24),
    ("59019", "7891033590193", "MALBEC LOÇÃO HIDRATANTE CORPORAL 200ML", "CORPO E BANHO", "MALBEC", 2, 115.44),
    ("84387", "7891033843879", "MALBEC DESODORANTE COLÔNIA V7 100ML", "PERFUME", "MALBEC", 1, 104.94),
    ("73614", "7891033736140", "COFFEE DESODORANTE COLÔNIA DUO MAN V2 100ML", "PERFUME", "COFFEE", 1, 135.92),
    ("55357", "7891033553570", "MALBEC EAU DE PARFUM 90ML", "PERFUME", "MALBEC", 3, 551.07),
    ("97441", "7891033974412", "GUIA EUDORA CICLO 12/2026", "MATERIAL DE APOIO", "EUDORA", 1, 5.46),
]


def conectar() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def criar_banco() -> None:
    with conectar() as con:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS produtos (
                codigo TEXT PRIMARY KEY,
                ean TEXT NOT NULL UNIQUE,
                nome TEXT NOT NULL,
                categoria TEXT NOT NULL,
                linha TEXT NOT NULL,
                qtd_compra INTEGER NOT NULL,
                compra_total REAL NOT NULL,
                ativo INTEGER NOT NULL DEFAULT 1,
                criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS coletas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                iniciada_em TEXT NOT NULL,
                finalizada_em TEXT,
                fonte TEXT NOT NULL DEFAULT 'Amazon Brasil',
                status TEXT NOT NULL,
                observacao TEXT
            );
            CREATE TABLE IF NOT EXISTS resultados_produto (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                coleta_id INTEGER NOT NULL REFERENCES coletas(id),
                codigo TEXT NOT NULL REFERENCES produtos(codigo),
                consulta TEXT NOT NULL,
                url_produto TEXT,
                qtd_ofertas INTEGER NOT NULL DEFAULT 0,
                erro TEXT,
                UNIQUE(coleta_id, codigo)
            );
            CREATE TABLE IF NOT EXISTS ofertas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                coleta_id INTEGER NOT NULL REFERENCES coletas(id),
                codigo TEXT NOT NULL REFERENCES produtos(codigo),
                preco REAL NOT NULL CHECK(preco >= 0),
                coletado_em TEXT NOT NULL,
                url_produto TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_ofertas_coleta_codigo
                ON ofertas(coleta_id, codigo);
            """
        )


def carregar_coleta_inicial() -> None:
    precos_path = ROOT / "work" / "precos_amazon.json"
    dados = json.loads(precos_path.read_text(encoding="utf-8"))
    instante = "2026-07-22T21:13:00-03:00"
    with conectar() as con:
        con.executemany(
            """INSERT INTO produtos(codigo,ean,nome,categoria,linha,qtd_compra,compra_total)
            VALUES(?,?,?,?,?,?,?) ON CONFLICT(codigo) DO UPDATE SET
            ean=excluded.ean,nome=excluded.nome,categoria=excluded.categoria,linha=excluded.linha,
            qtd_compra=excluded.qtd_compra,compra_total=excluded.compra_total""",
            PRODUTOS,
        )
        existente = con.execute(
            "SELECT id FROM coletas WHERE observacao = ?", ("Carga inicial dos HTMLs de 22/07/2026",)
        ).fetchone()
        if existente:
            print(f"Carga inicial já existe: coleta {existente['id']}")
            return
        cur = con.execute(
            "INSERT INTO coletas(iniciada_em, finalizada_em, status, observacao) VALUES (?, ?, ?, ?)",
            (instante, instante, "CONCLUIDA", "Carga inicial dos HTMLs de 22/07/2026"),
        )
        coleta_id = cur.lastrowid
        mapa = {item["codigo"]: item["precos"] for item in dados}
        for produto in PRODUTOS:
            codigo, ean = produto[0], produto[1]
            precos = mapa.get(codigo, [])
            con.execute(
                "INSERT INTO resultados_produto(coleta_id,codigo,consulta,qtd_ofertas,erro) VALUES(?,?,?,?,?)",
                (coleta_id, codigo, ean, len(precos), None if precos else "Sem ofertas na Amazon"),
            )
            con.executemany(
                "INSERT INTO ofertas(coleta_id,codigo,preco,coletado_em) VALUES(?,?,?,?)",
                [(coleta_id, codigo, preco, instante) for preco in precos],
            )
    print(f"Carga inicial gravada: coleta {coleta_id}")


def coletar_amazon() -> None:
    from playwright.sync_api import sync_playwright
    from amazon_ofertas import (
        abrir_primeiro_resultado,
        clicar_todas_ofertas,
        extrair_precos_ofertas,
        verificar_bloqueio,
    )

    criar_banco()
    inicio = datetime.now().astimezone().isoformat(timespec="seconds")
    with conectar() as con:
        cur = con.execute("INSERT INTO coletas(iniciada_em,status) VALUES(?,?)", (inicio, "EM_ANDAMENTO"))
        coleta_id = cur.lastrowid

    HTML_DIR.mkdir(exist_ok=True)
    PROFILE_DIR.mkdir(exist_ok=True)
    with sync_playwright() as pw:
        contexto = pw.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR), channel="chrome", headless=False,
            locale="pt-BR", viewport={"width": 1440, "height": 900},
        )
        pagina = contexto.pages[0] if contexto.pages else contexto.new_page()
        with conectar() as con:
            produtos = con.execute("SELECT * FROM produtos WHERE ativo=1 ORDER BY codigo").fetchall()
            for produto in produtos:
                codigo, ean = produto["codigo"], produto["ean"]
                url, erro, precos = "", None, []
                try:
                    url = abrir_primeiro_resultado(pagina, ean)
                    clicar_todas_ofertas(pagina)
                    pagina.wait_for_timeout(3000)
                    verificar_bloqueio(pagina)
                    (HTML_DIR / f"coleta_{coleta_id}_{codigo}.html").write_text(pagina.content(), encoding="utf-8")
                    precos = extrair_precos_ofertas(pagina)
                    if not precos:
                        erro = "Nenhuma oferta com preço encontrada"
                except Exception as exc:
                    erro = str(exc)
                agora = datetime.now().astimezone().isoformat(timespec="seconds")
                con.execute(
                    "INSERT INTO resultados_produto(coleta_id,codigo,consulta,url_produto,qtd_ofertas,erro) VALUES(?,?,?,?,?,?)",
                    (coleta_id, codigo, ean, url, len(precos), erro),
                )
                con.executemany(
                    "INSERT INTO ofertas(coleta_id,codigo,preco,coletado_em,url_produto) VALUES(?,?,?,?,?)",
                    [(coleta_id, codigo, preco, agora, url) for preco in precos],
                )
                con.commit()
                print(codigo, len(precos), erro or "OK", flush=True)
        contexto.close()
    fim = datetime.now().astimezone().isoformat(timespec="seconds")
    with conectar() as con:
        con.execute("UPDATE coletas SET finalizada_em=?, status=? WHERE id=?", (fim, "CONCLUIDA", coleta_id))


def exportar_json_relatorios() -> None:
    with conectar() as con:
        coleta = con.execute(
            "SELECT * FROM coletas WHERE status='CONCLUIDA' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if not coleta:
            raise RuntimeError("O banco ainda não possui coleta concluída.")
        ofertas = [dict(r) for r in con.execute(
            """
            SELECT o.id,o.coleta_id,o.codigo,p.ean,p.nome,p.categoria,p.linha,
                   o.preco,o.coletado_em,o.url_produto
            FROM ofertas o JOIN produtos p ON p.codigo=o.codigo
            ORDER BY o.coleta_id,o.codigo,o.preco
            """
        )]
        produtos = [dict(r) for r in con.execute(
            """
            SELECT p.*,rp.consulta,rp.url_produto,rp.qtd_ofertas,rp.erro
            FROM produtos p
            LEFT JOIN resultados_produto rp ON rp.codigo=p.codigo AND rp.coleta_id=?
            WHERE p.ativo=1 ORDER BY p.codigo
            """, (coleta["id"],)
        )]
    DATA_JSON.write_text(json.dumps({"coleta": dict(coleta), "produtos": produtos, "ofertas": ofertas}, ensure_ascii=False, indent=2), encoding="utf-8")


def gerar_relatorios() -> None:
    exportar_json_relatorios()
    if not NODE:
        raise RuntimeError("Node.js não encontrado. Instale o Node.js ou defina a variável NODE_BINARY.")
    subprocess.run([str(NODE), str(REPORT_BUILDER)], cwd=ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Banco histórico de preços Amazon e relatórios de venda")
    parser.add_argument(
        "acao",
        choices=["processar", "importar", "inicializar", "coletar", "relatorios", "atualizar"],
        nargs="?",
        default="processar",
    )
    parser.add_argument("--pdf", help="Caminho da nota fiscal em PDF")
    args = parser.parse_args()
    criar_banco()
    if args.acao in ("processar", "importar"):
        from importar_nf import importar_pdf

        caminho_pdf = args.pdf or input("Informe o caminho completo do PDF da nota fiscal: ").strip().strip('"')
        resultado = importar_pdf(caminho_pdf)
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
        if args.acao == "processar":
            coletar_amazon()
            gerar_relatorios()
    elif args.acao == "inicializar":
        carregar_coleta_inicial()
        gerar_relatorios()
    elif args.acao == "coletar":
        coletar_amazon()
    elif args.acao == "relatorios":
        gerar_relatorios()
    else:
        coletar_amazon()
        gerar_relatorios()


if __name__ == "__main__":
    main()
