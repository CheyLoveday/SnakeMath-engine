# Installation

Use an isolated environment with Python 3.12 or 3.13. The governed examples
also need Git. The release workflow qualifies Ubuntu, and verification commands
use POSIX filesystem facilities.

Create and activate an environment using the selected Python interpreter.

```sh
python3 -m venv .venv
. .venv/bin/activate
```

Install the experimental release wheel with the workflow extra.

```sh
python -m pip install 'snakemath[workflow] @ https://github.com/CheyLoveday/SnakeMath-engine/releases/download/v0.1.0a4/snakemath-0.1.0a4-py3-none-any.whl'
snakemath --version
snakemath workflows
```

For offline installation, first download the wheel and locked dependencies
where network access is available. Verify the published `SHA256SUMS` and keep
the selected files in a local wheelhouse. Use the same Python version to
install from that directory.

```sh
python -m pip install --no-index --find-links /path/to/wheelhouse \
  'snakemath[workflow]==0.1.0a4'
```

Install the base wheel when using `validate`, `plan`, `assess`, or packet
verification alone. The `workflow` extra supplies Snakemake for `run`.
See [release checks](release-checks.md) for building wheels or qualifying a
source distribution. Continue with the [quickstart](quickstart.md).
