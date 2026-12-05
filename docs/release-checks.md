# Public engine release checks

The public engine is the maintained source for the generic journal, packet
format and Snakemake runtime. Release snapshots keep the whole public history
replayable. Existing published tags and assets have fixed identities.

## Reproduce the gate locally

Use uv 0.5.7 and Python 3.12.8 or 3.13.1. The workflow runs both cells on Ubuntu
24.04 with 15 minutes per job. CI checks out without retaining Git credentials
and uses a read-only repository token. Package dependencies come from `uv.lock`. The build backend
is pinned to setuptools 80.9.0 and runs in an isolated environment.

Run this from the source root. The fresh temporary directory receives the
distributions and the independent consumer environments.

```bash
export UV_PYTHON=3.12.8
qa=$(mktemp -d)
uv sync --locked --all-extras --no-install-project
uv build --python .venv/bin/python --out-dir "$qa/dist"
uv pip install --python .venv/bin/python --no-deps "$qa"/dist/snakemath-*.whl
uv pip check --python .venv/bin/python
.venv/bin/ruff check src tests scripts
.venv/bin/mypy src
cp -R tests "$qa/tests"
engine_python="$PWD/.venv/bin/python"
(cd "$qa" && "$engine_python" -I -m pytest -q tests)
uv export --locked --all-extras --no-dev --no-emit-project --output-file "$qa/requirements.txt"
for archive in "$qa"/dist/snakemath-*.{whl,tar.gz}; do
    kind=wheel
    [[ "$archive" == *.whl ]] || kind=sdist
    uv venv --python "$UV_PYTHON" "$qa/$kind"
    uv pip sync --python "$qa/$kind/bin/python" "$qa/requirements.txt"
    uv pip install --python "$qa/$kind/bin/python" --no-deps "$archive"
    uv pip check --python "$qa/$kind/bin/python"
    "$qa/$kind/bin/python" -I scripts/release_smoke.py "$qa/consumer-$kind"
done
```

The full suite runs with no source tree on the import path and covers
extension, replacement and contradictory evidence. The installed smoke
runs a real Snakemake campaign, verifies its packet, rejects changed evidence,
and proves that the historic governed packet verifies against its archived
checkpoint after the live claim changes. Verification against the revised
checkpoint must reject that packet. Each consumer has its own environment.

## Publish from a selected revision

Record the source commit, both hosted matrix outcomes, artifact sizes and
SHA-256s. Inspect wheel and sdist membership and the MIT licence metadata.
Select the exact wheel and sdist for the next tag, publish them with their
checksums, and download both assets to check the released bytes against the
selected hashes. Publication is a separate release operation.

The GitHub Actions [workflow syntax][actions], [push and pull request
events][events], the selected [checkout][checkout] and [setup-uv][setup-uv]
inputs, [uv 0.5.7][uv], and Snakemake's [9.20.0 command-line interface][snakemake]
were checked on 5 December 2026. A hosted job qualifies the Ubuntu runner; the
local recipe qualifies its own host.

[actions]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[events]: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows
[checkout]: https://github.com/actions/checkout/blob/3d3c42e5aac5ba805825da76410c181273ba90b1/action.yml
[setup-uv]: https://github.com/astral-sh/setup-uv/blob/36300bab3f61b84e19f32b6bd26b7897f3c7e951/action.yml
[uv]: https://github.com/astral-sh/uv/blob/0.5.7/docs/guides/integration/github.md
[snakemake]: https://snakemake.readthedocs.io/en/v9.20.0/executing/cli.html
