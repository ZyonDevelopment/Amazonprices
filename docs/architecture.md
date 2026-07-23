# Arquitetura

## Fluxo principal

```mermaid
flowchart LR
    A[PDF da nota fiscal] --> B[Extração de texto e OCR]
    B --> C[Validação e deduplicação da NF]
    C --> D[(SQLite)]
    D --> E[Cadastro de produtos e custos]
    E --> F[Coletor Playwright]
    F --> G[Pesquisa por EAN]
    G --> H[Primeiro resultado não patrocinado]
    H --> I[Todas as ofertas]
    I --> D
    D --> J[Relatório bruto]
    D --> K[Análise consolidada]
    K --> L[Preço sugerido]
    L --> M[Lucro e margem]
```

## Banco de dados

```mermaid
erDiagram
    PRODUTOS ||--o{ RESULTADOS_PRODUTO : possui
    COLETAS ||--o{ RESULTADOS_PRODUTO : registra
    PRODUTOS ||--o{ OFERTAS : recebe
    COLETAS ||--o{ OFERTAS : agrupa
    NOTAS_FISCAIS ||--o{ NOTA_ITENS : contém
    NOTAS_FISCAIS ||--o{ NOTA_EVENTOS : recebe
    NOTAS_FISCAIS ||--o{ MOVIMENTACOES : gera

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

## Idempotência da nota fiscal

1. O SHA-256 identifica rapidamente um PDF já processado.
2. A chave de acesso é o identificador fiscal preferencial.
3. Sem chave legível, usa-se `CNPJ + modelo + série + número`.
4. Uma nota existente não recria itens nem a movimentação inicial.
5. Eventos inéditos são identificados por hash e inseridos separadamente.
6. Cancelamentos geram uma movimentação negativa apenas uma vez.
