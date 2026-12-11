## Resumo do PR

**Task vinculada:** `#TASK-`
**Responsável:** *(Cauã / Gabryel / Rafael)*
**Tipo de alteração:**
- [ ] `feat` (nova funcionalidade)
- [ ] `ml` (modelo / experimento / feature engineering)
- [ ] `ui` (interface / mapa 2D / cena 3D)
- [ ] `fix` (correção de bug)
- [ ] `docs` / `chore` / `test`

### O que foi feito e por quê
<!-- Descreva objetivamente o problema resolvido, as decisões técnicas e os arquivos principais modificados. -->

---

## Como Testar

```bash
# Cole aqui os comandos exatos para reproduzir e validar este PR
```

### Evidências Obrigatórias
- **Se mexeu em Python / ML / Backend:** cole o resumo da saída do `pytest` e as métricas reais medidas (com tamanho do dataset e tipo de split).
- **Se mexeu em Frontend / 2D / 3D:** anexe screenshot da tela funcionando e confirme `0` erros no Console do navegador.

---

## Checklist Antes de Solicitar Revisão

- [ ] A branch saiu da `main` atualizada e foi feito `git rebase origin/main` sem conflitos.
- [ ] Alterei apenas arquivos dentro do escopo da minha task (sem editar `Modelo De MVP/extracted_mvp/` manualmente).
- [ ] Todos os testes locais aplicáveis passaram (`pytest`, `python -m compileall`, `node --check` e teste no navegador).
- [ ] Não há chaves de API, `.env`, dados sigilosos ou caches pesados (`scratch/`) incluídos no commit.
- [ ] Docstrings/comentários explicando o *porquê* foram adicionados no código alterado e `python scripts/sync_docs.py --check` passou sem drift (`docs/API_CONTRACT.md`, `docs/PROJECT_INDEX.md`).
- [ ] Se houver mudança conceitual de contrato de API, arquitetura ou sprint, a documentação manual correspondente também foi atualizada.
