# Reference

If something is not here, the source file named in the last column is the
authority.

| page | covers | source |
|---|---|---|
| [Command line](cli.md) | every `journalkit` subcommand and flag | `journalkit/cli.py` |
| [Document format](document.md) | every key in a document YAML | `journalkit/spec.py` |
| [Booklets and variables](booklets.md) | every key in a booklet YAML, binding in signatures; `${…}` in text | `journalkit/booklet.py`, `journalkit/imposition.py`, `journalkit/variables.py` |
| [Modules](modules.md) | every built-in module and parameter | `journalkit/modules/` |
| [Theme](theme.md) | every theme key and its default | `journalkit/theme.py` |
| [Units and page sizes](units.md) | length syntax and named sizes | `journalkit/units.py`, `journalkit/spec.py` |
| [Project directory](project.md) | how a source resolves to a project | `journalkit/project.py` |
| [Python API](python-api.md) | the library, for scripts and modules | `journalkit/` |

What these pages describe is also kept as numbered, testable
[requirements](https://harrislapiroff.github.io/journalkit/requirements/index.html), each linked to the tests that verify it. A
reference page and its requirement change together.
