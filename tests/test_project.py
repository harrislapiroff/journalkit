"""The project directory: locating it, `init`, module autoloading, icons, `build`."""

import argparse

from journalkit import cli, spec
from journalkit.checks import check_grid
from journalkit.modules import REGISTRY
from journalkit.project import Project
from journalkit.render import Renderer
from support import EXAMPLE, ROOT


def test_project_locate():
    """@relation(JK-PRJ-011, scope=function)"""
    daily = EXAMPLE / "templates" / "daily.yaml"
    assert Project.locate(EXAMPLE).root == EXAMPLE, "a directory is itself"
    assert Project.locate(daily).root == EXAMPLE, "a file in templates/ climbs out of it"
    assert Project.locate(ROOT / "pyproject.toml").root == ROOT, "a bare file: its directory"
    assert Project.locate(EXAMPLE).templates() == sorted((EXAMPLE / "templates").glob("*.yaml"))


def test_init_scaffolds_and_never_overwrites(scaffold):
    """@relation(JK-PRJ-020, JK-PRJ-021, scope=function)"""
    assert (scaffold / "templates" / "daily.yaml").is_file()
    assert (scaffold / "modules" / "stamp.py").is_file()
    (scaffold / "templates" / "daily.yaml").write_text("document: mine\n")
    assert cli.cmd_init(argparse.Namespace(directory=str(scaffold)), log=lambda _: None) == 0
    assert (scaffold / "templates" / "daily.yaml").read_text() == "document: mine\n"


def test_project_modules_autoload(scaffold):
    """modules/*.py register their types with no `modules:` key in the YAML.

    @relation(JK-PRJ-014, JK-MOD-030, JK-MOD-032, scope=function)
    """
    loaded = Project(scaffold).load_modules()
    assert [p.name for p in loaded] == ["stamp.py"]
    assert "stamp" in REGISTRY
    # Loading again — a second document in the same process — must not
    # trip the registry's duplicate check.
    Project(scaffold).load_modules()

    document = spec.load(scaffold / "templates" / "daily.yaml")
    assert document.project.root == scaffold
    pages = Renderer(document).render_all()
    assert any('stroke-dasharray' in svg for _, svg in pages), "the stamp drew its dashes"


def test_packaged_icons_resolve_without_project_icons_dir():
    """The example has no icons/; `icon: sunrise` must come from the package.

    @relation(JK-PRJ-016, JK-REN-033, scope=function)
    """
    assert not (EXAMPLE / "icons").exists()
    document = spec.load(EXAMPLE / "templates" / "daily.yaml")
    assert document.icon_dirs[-1] == spec.BUILTIN_ICONS
    renderer = Renderer(document)
    assert "sunrise" in renderer.icons.names()
    icon = renderer.icons.get("sunrise")
    assert icon.vw > 0 and icon.vh > 0


def test_build_writes_into_project_out(scaffold, tmp_path):
    """@relation(JK-PRJ-017, JK-CLI-010, scope=function)"""
    assert cli.main(["build", str(scaffold)]) == 0
    written = sorted(p.name for p in (scaffold / "out").glob("*.svg"))
    assert written == ["daily-01-front.svg", "daily-02-back.svg"]
    # -o redirects, and a single file works as a source too.
    elsewhere = tmp_path / "elsewhere"
    assert cli.main(["build", str(scaffold / "templates" / "daily.yaml"), "-o", str(elsewhere)]) == 0
    assert sorted(p.name for p in elsewhere.glob("*.svg")) == written


def test_grid_check_passes_on_the_example():
    """@relation(JK-CLI-040, JK-QA-002, scope=function)"""
    lines = []
    violations = check_grid(Project(EXAMPLE).templates(), out=lines.append)
    assert violations == 0, "\n".join(lines)
    assert any("placements checked" in line for line in lines)
