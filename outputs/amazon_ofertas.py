from __future__ import annotations

import csv
import re
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote_plus

from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError, sync_playwright


BASE_DIR = Path(__file__).resolve().parent
HTML_DIR = BASE_DIR / "html_amazon"
PROFILE_DIR = BASE_DIR / "perfil_amazon"
CSV_SAIDA = BASE_DIR / "produtos_com_ofertas_amazon.csv"

PRODUTOS = [
    {"CODIGO": "47950", "EAN": "7891033479504", "NOME": "ZAAD EDP 95ML V6", "CATEGORIA": "PERFUME", "LINHA": "ZAAD", "QTD": 1, "COMPRA": "297,42"},
    {"CODIGO": "58335", "EAN": "7891033583355", "NOME": "SOUL BATOM LIQUIDO SEMI MATE MARROM 5ML", "CATEGORIA": "MAQUIAGEM", "LINHA": "SOUL", "QTD": 2, "COMPRA": "31,84"},
    {"CODIGO": "58334", "EAN": "7891033583348", "NOME": "SOUL BATOM LIQUIDO SEMI MATE PINK 5ML", "CATEGORIA": "MAQUIAGEM", "LINHA": "SOUL", "QTD": 2, "COMPRA": "31,84"},
    {"CODIGO": "58333", "EAN": "7891033583331", "NOME": "SOUL BATOM LIQUIDO SEMI MATE VERMELHO 5ML", "CATEGORIA": "MAQUIAGEM", "LINHA": "SOUL", "QTD": 2, "COMPRA": "31,84"},
    {"CODIGO": "76756", "EAN": "7891033767564", "NOME": "MALBEC SABONETE EM BARRA 2X80G", "CATEGORIA": "CORPO E BANHO", "LINHA": "MALBEC", "QTD": 2, "COMPRA": "54,24"},
    {"CODIGO": "59019", "EAN": "7891033590193", "NOME": "MALBEC LOCAO HIDRATANTE CORPORAL CUIDADOS V3 200ML", "CATEGORIA": "CORPO E BANHO", "LINHA": "MALBEC", "QTD": 2, "COMPRA": "115,44"},
    {"CODIGO": "84387", "EAN": "7891033843879", "NOME": "MALBEC DESODORANTE COLONIA V7 100ML", "CATEGORIA": "PERFUME", "LINHA": "MALBEC", "QTD": 1, "COMPRA": "104,94"},
    {"CODIGO": "73614", "EAN": "7891033736140", "NOME": "COFFEE DESODORANTE COLONIA DUO MAN V2 100ML", "CATEGORIA": "PERFUME", "LINHA": "COFFEE", "QTD": 1, "COMPRA": "135,92"},
    {"CODIGO": "55357", "EAN": "7891033553570", "NOME": "MALBEC EAU DE PARFUM 90ML", "CATEGORIA": "PERFUME", "LINHA": "MALBEC", "QTD": 3, "COMPRA": "551,07"},
    {"CODIGO": "97441", "EAN": "7891033974412", "NOME": "GUIA EUDORA CICLO 12 2026", "CATEGORIA": "MATERIAL DE APOIO", "LINHA": "EUDORA", "QTD": 1, "COMPRA": "5,46"},
]


def nome_arquivo(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "_", texto).strip("_").lower()


def preco_decimal(texto: str) -> float | None:
    if not texto:
        return None
    achado = re.search(r"(?:R\$\s*)?([0-9.]+,[0-9]{2})", texto)
    if not achado:
        return None
    try:
        return float(achado.group(1).replace(".", "").replace(",", "."))
    except ValueError:
        return None


def preco_brasileiro(valor: float | None) -> str:
    if valor is None:
        return ""
    return f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def salvar_html(page: Page, caminho: Path) -> None:
    caminho.write_text(page.content(), encoding="utf-8")


def verificar_bloqueio(page: Page) -> None:
    conteudo = page.locator("body").inner_text(timeout=10_000).lower()
    sinais = ("digite os caracteres", "enter the characters", "sorry, we just need")
    if any(sinal in conteudo for sinal in sinais):
        print("A Amazon solicitou uma verificação. Resolva-a no navegador.")
        input("Depois da verificação, pressione ENTER aqui para continuar: ")


def abrir_primeiro_resultado(page: Page, termo: str) -> str:
    url_busca = f"https://www.amazon.com.br/s?k={quote_plus(termo)}"
    page.goto(url_busca, wait_until="domcontentloaded", timeout=60_000)
    verificar_bloqueio(page)

    resultados = page.locator("div[data-component-type='s-search-result'][data-asin]:not([data-asin=''])")
    resultados.first.wait_for(state="visible", timeout=30_000)
    primeiro = None
    for indice in range(resultados.count()):
        candidato = resultados.nth(indice)
        texto = candidato.inner_text().lower()
        patrocinado = (
            "patrocinado" in texto
            or candidato.locator("text=/Patrocinado|Sponsored/i").count() > 0
            or candidato.get_attribute("data-component-type") == "sp-sponsored-result"
        )
        if not patrocinado:
            primeiro = candidato
            break
    if primeiro is None:
        raise RuntimeError("Nenhum resultado não patrocinado foi encontrado.")

    links = primeiro.locator("h2 a, a.a-link-normal.s-no-outline")
    href = links.first.get_attribute("href")
    if not href:
        raise RuntimeError("O primeiro resultado não possui link de produto.")

    if href.startswith("/"):
        href = "https://www.amazon.com.br" + href
    page.goto(href, wait_until="domcontentloaded", timeout=60_000)
    verificar_bloqueio(page)
    return page.url


def clicar_todas_ofertas(page: Page) -> bool:
    seletores = [
        "#buybox-see-all-buying-choices-announce",
        "a[href*='/gp/offer-listing/']",
        "a[href*='offer-listing']",
        "text=/Ver todas (as )?(opções|ofertas) de compra/i",
        "text=/Novo e usado/i",
    ]
    for seletor in seletores:
        alvo = page.locator(seletor).first
        try:
            if alvo.is_visible(timeout=1_500):
                alvo.click(timeout=5_000)
                try:
                    page.wait_for_load_state("domcontentloaded", timeout=15_000)
                except PlaywrightTimeoutError:
                    pass
                return True
        except PlaywrightTimeoutError:
            continue
    return False


def extrair_precos_ofertas(page: Page) -> list[float]:
    seletores_oferta = [
        "#aod-offer",
        ".aod-offer",
        "div[data-csa-c-type='item'][id*='offer']",
        "div.olpOffer",
    ]

    ofertas = None
    for seletor in seletores_oferta:
        localizador = page.locator(seletor)
        if localizador.count() > 0:
            ofertas = localizador
            break

    precos: list[float] = []
    if ofertas is not None:
        for indice in range(ofertas.count()):
            bloco = ofertas.nth(indice)
            inteiro = bloco.locator(".a-price-whole").first
            centavos = bloco.locator(".a-price-fraction").first
            preco = None
            if inteiro.count() and centavos.count():
                digitos = re.sub(r"\D", "", inteiro.inner_text())
                fracao = re.sub(r"\D", "", centavos.inner_text())[:2]
                if digitos and fracao:
                    preco = float(f"{digitos}.{fracao}")
            if preco is None:
                textos = bloco.locator(".a-price .a-offscreen, .olpOfferPrice").all_inner_texts()
                preco = next((preco_decimal(t) for t in textos if preco_decimal(t) is not None), None)
            if preco is not None:
                precos.append(preco)

    if not precos:
        textos = page.locator("#corePriceDisplay_desktop_feature_div .a-price .a-offscreen, #priceblock_ourprice, #priceblock_dealprice").all_inner_texts()
        precos = [valor for texto in textos if (valor := preco_decimal(texto)) is not None]

    return precos


def pesquisar_produto(page: Page, produto: dict[str, object]) -> dict[str, object]:
    codigo = str(produto["CODIGO"])
    termo = str(produto.get("EAN") or f"{produto['NOME']} O Boticario")
    print(f"\n[{codigo}] Pesquisando: {termo}")

    resultado = dict(produto)
    resultado.update({"URL_PRODUTO": "", "QTD_OFERTAS": 0, "PRECO_MINIMO": "", "PRECO_MAXIMO": ""})

    try:
        url_produto = abrir_primeiro_resultado(page, termo)
        resultado["URL_PRODUTO"] = url_produto
        salvar_html(page, HTML_DIR / f"{codigo}_{nome_arquivo(str(produto['NOME']))}_produto.html")

        clicar_todas_ofertas(page)
        page.wait_for_timeout(3_000)
        verificar_bloqueio(page)
        salvar_html(page, HTML_DIR / f"{codigo}_{nome_arquivo(str(produto['NOME']))}_ofertas.html")

        precos = extrair_precos_ofertas(page)
        resultado["QTD_OFERTAS"] = len(precos)
        resultado["PRECO_MINIMO"] = preco_brasileiro(min(precos)) if precos else ""
        resultado["PRECO_MAXIMO"] = preco_brasileiro(max(precos)) if precos else ""
        print(f"Ofertas: {len(precos)} | mínimo: {resultado['PRECO_MINIMO']} | máximo: {resultado['PRECO_MAXIMO']}")
    except Exception as erro:
        print(f"Falha no produto {codigo}: {erro}")
        resultado["ERRO"] = str(erro)

    return resultado


def salvar_csv(resultados: list[dict[str, object]]) -> None:
    colunas = [
        "CODIGO", "EAN", "NOME", "CATEGORIA", "LINHA", "QTD", "COMPRA",
        "URL_PRODUTO", "QTD_OFERTAS", "PRECO_MINIMO", "PRECO_MAXIMO", "ERRO",
    ]
    with CSV_SAIDA.open("w", newline="", encoding="utf-8-sig") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=colunas, delimiter=";")
        escritor.writeheader()
        for resultado in resultados:
            escritor.writerow({coluna: resultado.get(coluna, "") for coluna in colunas})


def main() -> None:
    HTML_DIR.mkdir(parents=True, exist_ok=True)
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as playwright:
        contexto = playwright.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            channel="chrome",
            headless=False,
            locale="pt-BR",
            viewport={"width": 1440, "height": 900},
            args=["--start-maximized"],
        )
        page = contexto.pages[0] if contexto.pages else contexto.new_page()
        resultados: list[dict[str, object]] = []

        for produto in PRODUTOS:
            resultados.append(pesquisar_produto(page, produto))
            salvar_csv(resultados)
            time.sleep(2)

        contexto.close()

    print(f"\nConcluído. Resultado salvo em: {CSV_SAIDA}")
    print(f"HTMLs completos salvos em: {HTML_DIR}")


if __name__ == "__main__":
    main()
