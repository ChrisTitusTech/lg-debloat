#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
find tv tools requirements.sh -name '*.sh' -exec sh -c 'for script do sh -n "$script" || exit; done' sh {} +
find tv tools requirements.sh -name '*.sh' -exec shellcheck {} +
find tv tools requirements.sh -name '*.sh' -exec shfmt -d {} +
python3 lg-debloat.py --help >/dev/null
python3 -m unittest discover -s tests -p 'test_*.py'
python3 tools/privacy-check.py
