"""Testes de integridade para regras de IA e sincronização automática de documentação."""

from __future__ import annotations

from pathlib import Path

from scripts import sync_docs

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_ai_instruction_files_enforce_docs_sync_and_comments() -> None:
    """Garante que AGENTS.md, CLAUDE.md e copilot-instructions existem e referenciam sync_docs.py."""
    for rel in ("AGENTS.md", "CLAUDE.md", ".github/copilot-instructions.md"):
        target = REPO_ROOT / rel
        assert target.exists(), f"Arquivo obrigatório de regra de IA ausente: {rel}"
        content = target.read_text(encoding="utf-8")
        assert "scripts/sync_docs.py" in content, f"{rel} deve instruir o uso de scripts/sync_docs.py"


def test_generated_docs_are_in_sync_with_code() -> None:
    """Falha se rotas OpenAPI, módulos, presets ou testes divergirem de PROJECT_INDEX.md / API_CONTRACT.md."""
    ok, drifted = sync_docs.run_sync(repo_root=REPO_ROOT, check_only=True)
    drifted_rel = [p.relative_to(REPO_ROOT).as_posix() for p in drifted]
    assert ok and not drifted, (
        f"Documentação desatualizada em {drifted_rel}. Execute `python scripts/sync_docs.py`."
    )


def test_openapi_sync_preserves_manual_sections() -> None:
    """Valida que a atualização OpenAPI mantém intacto o texto humano fora dos marcadores."""
    manual_header = "# Contrato\n\nTexto manual preservado.\n"
    spec = sync_docs._extract_openapi_spec(REPO_ROOT)
    block = sync_docs._render_openapi_section(spec)
    merged = sync_docs._merge_openapi_into_contract(manual_header, block)

    assert "Texto manual preservado." in merged
    assert sync_docs.OPENAPI_START_MARKER in merged
    assert "/api/v1/predict" in merged
    assert "/api/v1/reports/{prediction_id}" in merged
