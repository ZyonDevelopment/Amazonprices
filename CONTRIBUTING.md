# Contribuindo

1. Crie uma branch a partir de `main`.
2. Mantenha bancos, HTMLs, relatórios e perfis do navegador fora do commit.
3. Valide a sintaxe Python antes de abrir um pull request:

```powershell
python -m py_compile sistema_precos.py outputs\sistema_precos.py outputs\amazon_ofertas.py outputs\importar_nf.py
```

4. Teste a geração dos relatórios com uma cópia local do banco.
5. Descreva no pull request qualquer alteração de seletor da Amazon ou de regra de preço.
