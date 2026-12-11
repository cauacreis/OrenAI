"""Sincroniza documentação técnica viva com o código-fonte real da OrenAI.

Extrai rotas/schemas diretamente de `create_app().openapi()`, lê docstrings via AST
sem executar módulos pesados e inventaria presets CSV e suítes de testes.

Uso:
    python scripts/sync_docs.py             # Atualiza docs/API_CONTRACT.md e docs/PROJECT_INDEX.md
    python scripts/sync_docs.py --check     # Valida sem escrever (exit 1 se houver drift)
    python scripts/sync_docs.py --changelog # Atualiza também docs/CHANGELOG.md a partir do git log
"""

from __future__ import annotations

import argparse
import ast
import csv
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT: Path = Path(__file__).resolve().parent.parent
API_CONTRACT_PATH: Path = REPO_ROOT / "docs" / "API_CONTRACT.md"
PROJECT_INDEX_PATH: Path = REPO_ROOT / "docs" / "PROJECT_INDEX.md"
CHANGELOG_PATH: Path = REPO_ROOT / "docs" / "CHANGELOG.md"

OPENAPI_START_MARKER: str = "<!-- AUTO-SYNC:OPENAPI:START -->"
OPENAPI_END_MARKER: str = "<!-- AUTO-SYNC:OPENAPI:END -->"

PYTHON_DIRS: tuple[str, ...] = ("backend", "agents", "mapda", "xai", "scripts")
JS_GLOBS: tuple[str, ...] = ("mvp/*.js", "mvp/modules/*.js")
CSV_DIRS: tuple[tuple[str, str], ...] = (
    ("mvp/demo-data", "Presets do MVP Web"),
    ("data/goias_sgb/processed", "Presets Auditados SGB/Goiás"),
)
TEST_SUBDIRS: tuple[str, ...] = ("backend", "ml", "integration", "e2e", "frontend")


def _normalize_newlines(text: str) -> str:
    """Normaliza quebras de linha para evitar falsos positivos entre Windows (CRLF) e Linux (LF)."""
    return text.replace("\r\n", "\n").rstrip("\n") + "\n"


def _escape_md_cell(value: str) -> str:
    """Escapa pipes e quebras de linha para manter tabelas Markdown íntegras."""
    return value.replace("|", "\\|").replace("\n", " ").strip()


def _extract_openapi_spec(repo_root: Path) -> dict[str, Any]:
    """Carrega o schema OpenAPI vivo sem disparar lifespan/banco ou side effects."""
    root_str = str(repo_root)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)

    from backend.main import create_app

    app = create_app()
    return app.openapi()


def _render_openapi_section(spec: dict[str, Any]) -> str:
    """Renderiza tabelas determinísticas de endpoints e schemas Pydantic a partir do OpenAPI."""
    lines: list[str] = [
        OPENAPI_START_MARKER,
        "## 3. Referência Viva OpenAPI (Gerada Automaticamente)",
        "",
        "> **Não edite manualmente este bloco.** Alterações em rotas, tags ou schemas em "
        "`backend/` devem ser refletidas executando `python scripts/sync_docs.py`.",
        "",
        "### Endpoints Registrados",
        "",
        "| Método | Rota | Tags | Autenticação | Resumo |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]

    paths: dict[str, dict[str, Any]] = spec.get("paths", {})
    http_methods = ("get", "post", "put", "patch", "delete")

    for path in sorted(paths):
        path_item = paths[path]
        for method in http_methods:
            op = path_item.get(method)
            if not op:
                continue
            tags = ", ".join(op.get("tags") or ["-"])
            # Rotas protegidas por Depends(get_current_auth) expoem X-API-Key/Authorization via headers no OpenAPI.
            sec_list = op.get("security") or []
            header_params = {
                str(param.get("name", "")).lower()
                for param in (op.get("parameters") or [])
                if param.get("in") == "header"
            }
            if sec_list:
                sec_names = sorted({k for item in sec_list for k in item.keys()})
                auth_label = ", ".join(sec_names)
            elif "x-api-key" in header_params or "authorization" in header_params:
                auth_label = "X-API-Key / Bearer"
            else:
                auth_label = "Pública"
            summary = _escape_md_cell(
                op.get("summary") or op.get("operationId") or "(sem resumo)"
            )
            lines.append(
                f"| `{method.upper()}` | `{path}` | `{tags}` | `{auth_label}` | {summary} |"
            )

    schemas: dict[str, Any] = spec.get("components", {}).get("schemas", {})
    lines.extend(
        [
            "",
            "### Schemas Pydantic",
            "",
            "| Schema | Campos Principais |",
            "| :--- | :--- |",
        ]
    )

    for schema_name in sorted(schemas):
        schema_def = schemas[schema_name]
        props = schema_def.get("properties") or {}
        required = set(schema_def.get("required") or [])
        if props:
            formatted = [
                f"`{name}{'*' if name in required else ''}`"
                for name in list(props.keys())[:8]
            ]
            if len(props) > 8:
                formatted.append(f"+{len(props) - 8}")
            fields_desc = ", ".join(formatted)
        elif "enum" in schema_def:
            enum_vals = ", ".join(f"`{v}`" for v in schema_def["enum"][:6])
            fields_desc = f"Enum: {enum_vals}"
        else:
            fields_desc = "(sem campos declarados)"
        lines.append(f"| `{schema_name}` | {fields_desc} |")

    lines.append(OPENAPI_END_MARKER)
    return "\n".join(lines) + "\n"


def _merge_openapi_into_contract(current_text: str, openapi_block: str) -> str:
    """Atualiza apenas o bloco marcado em API_CONTRACT.md preservando a documentação humana."""
    normalized = _normalize_newlines(current_text)
    if OPENAPI_START_MARKER in normalized and OPENAPI_END_MARKER in normalized:
        before, rest = normalized.split(OPENAPI_START_MARKER, 1)
        _, after = rest.split(OPENAPI_END_MARKER, 1)
        merged = before.rstrip("\n") + "\n\n" + openapi_block.strip("\n") + "\n" + after.lstrip("\n")
        return _normalize_newlines(merged)

    base = normalized.rstrip("\n") + "\n\n---\n\n" + openapi_block
    return _normalize_newlines(base)


def _extract_python_module_summary(py_file: Path) -> str:
    """Extrai a primeira linha da docstring via AST sem importar nem executar o arquivo."""
    try:
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return "(erro ao ler docstring)"
    doc = ast.get_docstring(tree)
    if not doc:
        return "(sem docstring de módulo)"
    first_line = next((line.strip() for line in doc.splitlines() if line.strip()), "")
    return first_line or "(sem docstring de módulo)"


def _extract_js_module_summary(js_file: Path) -> str:
    """Extrai o primeiro bloco JSDoc (`/** ... */`) ou comentário de cabeçalho do arquivo JS."""
    try:
        head = "\n".join(js_file.read_text(encoding="utf-8").splitlines()[:25])
    except OSError:
        return "(erro ao ler arquivo)"

    block_match = re.match(r"^\s*/\*\*([\s\S]*?)\*/", head)
    if block_match:
        for raw in block_match.group(1).splitlines():
            cleaned = re.sub(r"^\s*\*?\s*", "", raw).strip()
            if cleaned and not cleaned.startswith("@"):
                return cleaned

    line_match = re.match(r"^\s*//\s*(.+)", head)
    if line_match:
        return line_match.group(1).strip()

    return "(sem comentário de módulo no cabeçalho)"


def _summarize_csv(csv_file: Path) -> tuple[int, int, str]:
    """Conta linhas de dados, colunas e retorna amostra do cabeçalho CSV."""
    try:
        with csv_file.open(encoding="utf-8", errors="replace") as handle:
            first_line = handle.readline()
            delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
            handle.seek(0)
            rows = list(csv.reader(handle, delimiter=delimiter))
    except OSError:
        return 0, 0, "(erro ao ler CSV)"

    if not rows:
        return 0, 0, "(vazio)"
    headers = [h.strip() for h in rows[0] if h.strip()]
    preview = ", ".join(f"`{h}`" for h in headers[:6])
    if len(headers) > 6:
        preview += f", +{len(headers) - 6}"
    return max(0, len(rows) - 1), len(headers), preview


def _count_tests_in_file(test_file: Path) -> int:
    """Conta casos de teste (`def test_*` em Python ou asserções `PASS:` em smoke `.mjs`)."""
    if test_file.suffix == ".py":
        try:
            tree = ast.parse(test_file.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            return 0
        return sum(
            1
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name.startswith("test_")
        )

    if test_file.suffix == ".mjs":
        try:
            content = test_file.read_text(encoding="utf-8")
        except OSError:
            return 0
        passes = re.findall(r"PASS:", content)
        return len(passes) if passes else 1

    return 0


def _render_project_index(repo_root: Path, spec: dict[str, Any]) -> str:
    """Gera o inventário técnico vivo do repositório (`docs/PROJECT_INDEX.md`)."""
    lines: list[str] = [
        "# OrenAI — Índice Técnico Vivo (`PROJECT_INDEX.md`)",
        "",
        "> **Arquivo gerado automaticamente por `python scripts/sync_docs.py`.**  ",
        "> Não edite manualmente: altere docstrings, schemas Pydantic ou datasets no código e rode o script.",
        "",
        "---",
        "",
        "## 1. Módulos Python",
        "",
        "| Arquivo | Descrição (Docstring do Módulo) |",
        "| :--- | :--- |",
    ]

    for pkg in PYTHON_DIRS:
        pkg_dir = repo_root / pkg
        if not pkg_dir.exists():
            continue
        for py_file in sorted(pkg_dir.rglob("*.py")):
            if "__pycache__" in py_file.parts:
                continue
            rel = py_file.relative_to(repo_root).as_posix()
            summary = _escape_md_cell(_extract_python_module_summary(py_file))
            lines.append(f"| `{rel}` | {summary} |")

    lines.extend(
        [
            "",
            "## 2. Módulos Frontend (`mvp/`)",
            "",
            "| Arquivo | Descrição (Cabeçalho JSDoc) |",
            "| :--- | :--- |",
        ]
    )

    js_files: list[Path] = []
    for pattern in JS_GLOBS:
        js_files.extend(repo_root.glob(pattern))
    for js_file in sorted({p.resolve(): p for p in js_files}.values()):
        rel = js_file.relative_to(repo_root).as_posix()
        summary = _escape_md_cell(_extract_js_module_summary(js_file))
        lines.append(f"| `{rel}` | {summary} |")

    lines.extend(
        [
            "",
            "## 3. Datasets e Presets CSV",
            "",
            "| Grupo | Arquivo | Amostras | Colunas | Cabeçalho (amostra) |",
            "| :--- | :--- | ---: | ---: | :--- |",
        ]
    )

    for rel_dir, label in CSV_DIRS:
        target_dir = repo_root / rel_dir
        if not target_dir.exists():
            continue
        for csv_file in sorted(target_dir.glob("*.csv")):
            rel = csv_file.relative_to(repo_root).as_posix()
            row_count, col_count, preview = _summarize_csv(csv_file)
            lines.append(
                f"| {label} | `{rel}` | {row_count} | {col_count} | {preview} |"
            )

    lines.extend(
        [
            "",
            "## 4. Suítes de Testes Automatizados",
            "",
            "| Camada | Arquivo | Casos |",
            "| :--- | :--- | ---: |",
        ]
    )

    total_tests = 0
    for suite in TEST_SUBDIRS:
        suite_dir = repo_root / "tests" / suite
        if not suite_dir.exists():
            continue
        test_files = sorted(
            [p for p in suite_dir.glob("test_*.py")] + [p for p in suite_dir.glob("*.mjs")]
        )
        for test_file in test_files:
            rel = test_file.relative_to(repo_root).as_posix()
            count = _count_tests_in_file(test_file)
            total_tests += count
            lines.append(f"| `{suite}` | `{rel}` | {count} |")

    lines.append(f"| **Total** | — | **{total_tests}** |")
    lines.extend(["", "---", "", _render_openapi_section(spec).strip("\n")])

    return _normalize_newlines("\n".join(lines))


def _render_changelog(repo_root: Path, limit: int = 40) -> str:
    """Gera `docs/CHANGELOG.md` de forma determinística a partir dos merges/commits recentes na `main`."""
    lines: list[str] = [
        "# OrenAI — Histórico de Atualizações (`CHANGELOG.md`)",
        "",
        "> **Arquivo atualizado automaticamente pós-merge na `main` via `python scripts/sync_docs.py --changelog`.**",
        "",
        "## Entregas Recentes na `main`",
        "",
        "| Data | Commit | Descrição |",
        "| :--- | :--- | :--- |",
    ]

    # Prioriza commits de merge (PRs); se não houver merges no histórico curto, lista commits normais.
    cmd = [
        "git",
        "-C",
        str(repo_root),
        "log",
        "--merges",
        f"-n{limit}",
        "--pretty=format:%cs|%h|%s",
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    rows = [line for line in res.stdout.splitlines() if "|" in line]
    if not rows:
        fallback = subprocess.run(
            ["git", "-C", str(repo_root), "log", f"-n{limit}", "--pretty=format:%cs|%h|%s"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        rows = [line for line in fallback.stdout.splitlines() if "|" in line]

    for row in rows:
        date_str, sha, subject = row.split("|", 2)
        if subject.startswith("Merge branch 'main'"):
            continue
        lines.append(f"| {date_str} | `{sha}` | {_escape_md_cell(subject)} |")

    return _normalize_newlines("\n".join(lines))


def run_sync(
    *,
    repo_root: Path = REPO_ROOT,
    check_only: bool = False,
    include_changelog: bool = False,
) -> tuple[bool, list[Path]]:
    """Executa a sincronização ou verificação de drift dos arquivos de documentação.

    Retorna `(is_clean_or_updated, changed_paths)`:
    - Em modo `check_only=True`: `is_clean_or_updated` é `True` apenas quando não há divergência.
    - Em modo escrita: atualiza os arquivos divergentes e retorna a lista dos alterados.
    """
    spec = _extract_openapi_spec(repo_root)
    openapi_block = _render_openapi_section(spec)

    contract_path = repo_root / "docs" / "API_CONTRACT.md"
    index_path = repo_root / "docs" / "PROJECT_INDEX.md"
    changelog_path = repo_root / "docs" / "CHANGELOG.md"

    current_contract = contract_path.read_text(encoding="utf-8") if contract_path.exists() else ""
    expected_contract = _merge_openapi_into_contract(current_contract, openapi_block)
    expected_index = _render_project_index(repo_root, spec)

    targets: list[tuple[Path, str]] = [
        (contract_path, expected_contract),
        (index_path, expected_index),
    ]
    if include_changelog:
        targets.append((changelog_path, _render_changelog(repo_root)))

    drifted: list[Path] = []
    for path, expected in targets:
        current = _normalize_newlines(path.read_text(encoding="utf-8")) if path.exists() else ""
        if current != expected:
            drifted.append(path)
            if not check_only:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(expected, encoding="utf-8", newline="\n")

    if check_only:
        return (len(drifted) == 0), drifted
    return True, drifted


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada CLI de `scripts/sync_docs.py`."""
    parser = argparse.ArgumentParser(
        description="Sincroniza e valida documentação técnica da OrenAI a partir do código-fonte."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verifica se a documentação está sincronizada (não grava arquivos; exit 1 em caso de drift).",
    )
    parser.add_argument(
        "--changelog",
        action="store_true",
        help="Atualiza também docs/CHANGELOG.md a partir do histórico de merges/commits.",
    )
    args = parser.parse_args(argv)

    ok, files = run_sync(
        repo_root=REPO_ROOT,
        check_only=args.check,
        include_changelog=args.changelog,
    )

    if args.check:
        if not ok:
            rel_list = ", ".join(p.relative_to(REPO_ROOT).as_posix() for p in files)
            print(f"DRIFT DE DOCUMENTACAO DETECTADO em: {rel_list}", file=sys.stderr)
            print("Rode `python scripts/sync_docs.py` e inclua as atualizacoes no commit.", file=sys.stderr)
            return 1
        print("OK: Documentacao sincronizada com OpenAPI, modulos, datasets e testes.")
        return 0

    if files:
        for p in files:
            print(f"UPDATED: {p.relative_to(REPO_ROOT).as_posix()}")
    else:
        print("OK: Nenhuma alteracao de documentacao necessaria.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
