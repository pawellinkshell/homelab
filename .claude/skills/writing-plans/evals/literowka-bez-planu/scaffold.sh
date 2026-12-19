#!/usr/bin/env bash
# Seeds a typo in one heading for this case.
set -eu
sed -i 's|^## Adresacja sieci |## Adresajca sieci |' .ai/infra/nodes/network/kod/README.md
grep -q '^## Adresajca sieci ' .ai/infra/nodes/network/kod/README.md
