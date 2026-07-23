# Monitor de preços Amazon

Sistema local para pesquisar produtos na Amazon Brasil por EAN, armazenar o histórico de ofertas em SQLite e gerar relatórios de preço e rentabilidade.

## Funcionalidades

- pesquisa pelo EAN do produto;
- ignora anúncios patrocinados e seleciona o primeiro resultado orgânico;
- abre todas as opções de compra;
- registra cada oferta com data e hora;
- preserva o histórico entre execuções;
- gera relatório bruto com uma linha por oferta;
- gera análise consolidada com mínimo, máximo, média, moda, preço sugerido, lucro e margem.

## Regra de preço sugerido

O preço sugerido é o maior valor entre a média e a moda da coleta mais recente. Quando não há repetição de preços, a média substitui a moda.

## Requisitos

- Python 3.11 ou superior;
- Google Chrome;
- Windows 10/11 para o OCR nativo de PDFs digitalizados;
- Node.js para geração dos relatórios Excel;
- runtime Codex com `@oai/artifact-tool` disponível para os relatórios.

## Instalação

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install chrome
```

Se o Node.js não estiver no `PATH`, defina `NODE_BINARY` com o caminho completo do executável.

## Uso

Fluxo completo: solicitar/importar a NF, atualizar o banco, pesquisar a Amazon e gerar o relatório:

```powershell
python sistema_precos.py
```

Também é possível informar o caminho sem aguardar a pergunta:

```powershell
python sistema_precos.py processar --pdf "C:\Notas\nota.pdf"
```

Importar somente a nota fiscal, sem consultar a Amazon:

```powershell
python sistema_precos.py importar --pdf "C:\Notas\nota.pdf"
```

Criar o banco e carregar a coleta inicial de demonstração disponível:

```powershell
python sistema_precos.py inicializar
```

Executar uma nova coleta e atualizar os relatórios:

```powershell
python sistema_precos.py atualizar
```

Executar somente a coleta:

```powershell
python sistema_precos.py coletar
```

Gerar novamente os relatórios usando o banco existente:

```powershell
python sistema_precos.py relatorios
```

## Arquivos gerados

Os arquivos abaixo são criados localmente em `outputs/` e não são enviados ao GitHub:

- `precos_amazon.db` — banco SQLite;
- `relatorio_precos_e_analise.xlsx` — arquivo único com as abas `Preços Brutos` e `Análise Consolidada`;
- `html_amazon/` — páginas HTML usadas na auditoria.

## Controle de notas fiscais

- a chave de acesso é o identificador principal;
- quando a chave não estiver legível, usa-se CNPJ, modelo, série e número;
- reenviar a mesma NF não duplica itens nem movimentações;
- PDFs idênticos são identificados pelo SHA-256 antes do OCR;
- novos eventos da mesma NF são adicionados ao histórico;
- cancelamentos geram movimentações negativas de compensação;
- o hash do PDF e o caminho original ficam registrados para auditoria.
- se os itens extraídos não fecharem com o total da NF, a carga é interrompida para revisão.

## Arquitetura

Consulte [docs/architecture.md](docs/architecture.md) para o fluxo, estrutura do banco e organização do projeto.

## Observações

- A Amazon pode apresentar CAPTCHA ou alterar a estrutura das páginas.
- Use intervalos moderados entre consultas e respeite os termos do site.
- Não versione perfis do navegador, bancos, HTMLs ou relatórios que possam conter dados locais.
