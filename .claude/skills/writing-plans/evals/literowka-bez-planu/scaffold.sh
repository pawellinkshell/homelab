#!/usr/bin/env bash
# Seeds a typo in one heading for this case.
set -eu
sed -i 's|^## Adresacja sieci |## Adresajca sieci |' docs/service-addresses.md
grep -q '^## Adresajca sieci ' docs/service-addresses.md
