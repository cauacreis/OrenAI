# Instruções de Repositório — OrenAI

Siga todas as regras definidas em [`AGENTS.md`](../AGENTS.md) e [`CONTRIBUTING.md`](../CONTRIBUTING.md):
- Todo código novo ou alterado deve incluir docstrings/JSDoc e comentários curtos explicando decisões não óbvias e invariantes (`RN-003`, *Spatial Block CV*, segurança, CRS/UTM).
- Ao alterar endpoints, schemas Pydantic, módulos (`backend/`, `agents/`, `mapda/`, `xai/`, `mvp/`, `scripts/`), presets CSV ou testes, rode `python scripts/sync_docs.py` para manter `docs/API_CONTRACT.md` e `docs/PROJECT_INDEX.md` sincronizados e passe `python scripts/sync_docs.py --check`.
