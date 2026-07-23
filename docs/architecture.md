# Arquitetura

## Fluxo principal

```mermaid
flowchart LR
    A[Cadastro de produtos] --> B[Coletor Playwright]
    B --> C[Pesquisa por EAN]
    C --> D[Primeiro resultado não patrocinado]
    D --> E[Todas as ofertas]
    E --> F[(SQLite)]
    F --> G[Relatório bruto]
    F --> H[Análise consolidada]
    H --> I[Preço sugerido]
    I --> J[Lucro e margem]
```

## Banco de dados

```mermaid
erDiagram
    PRODUTOS ||--o{ RESULTADOS_PRODUTO : possui
    COLETAS ||--o{ RESULTADOS_PRODUTO : registra
    PRODUTOS ||--o{ OFERTAS : recebe
    COLETAS ||--o{ OFERTAS : agrupa

    PRODUTOS {
        text codigo PK
        text ean UK
        text nome
        text categoria
        text linha
        integer qtd_compra
        real compra_total
    }
    COLETAS {
        integer id PK
        text iniciada_em
        text finalizada_em
        text status
    }
    RESULTADOS_PRODUTO {
        integer id PK
        integer coleta_id FK
        text codigo FK
        text url_produto
        integer qtd_ofertas
        text erro
    }
    OFERTAS {
        integer id PK
        integer coleta_id FK
        text codigo FK
        real preco
        text coletado_em
    }
```

## Cálculos

- custo unitário = compra total ÷ quantidade comprada;
- preço sugerido = maior valor entre média e moda;
- sem repetição, a moda assume a média;
- lucro unitário = preço sugerido − custo unitário;
- lucro total = lucro unitário × quantidade;
- margem = lucro unitário ÷ preço sugerido.
