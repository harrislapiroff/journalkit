"""StrictDoc configuration for JournalKit's requirements (``requirements/``).

    .venv/bin/python tools/dev.py reqs      # validate + export HTML to requirements/out/
    .venv/bin/python tools/dev.py reqs --diff origin/main   # + what changed since main
    .venv/bin/strictdoc server .            # browse and edit at http://localhost:5111

Read by StrictDoc only; JournalKit itself never imports this file.
"""

from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    return ProjectConfig(
        project_title="JournalKit requirements",
        project_features=[
            "REQUIREMENT_TO_SOURCE_TRACEABILITY",
            "TABLE_SCREEN",
            "TRACEABILITY_SCREEN",
            "DIFF",                 # diff.html + changelog.html with --generate-diff-git
        ],
        include_doc_paths=["requirements/**"],
        exclude_doc_paths=["requirements/out/**"],
        source_root_path=".",
        include_source_paths=["tests/**"],
    )
