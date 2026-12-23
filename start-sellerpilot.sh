#!/bin/sh
# Starts SellerPilot. The ledger is kept in the folder "data" next to this file.
cd "$(dirname "$0")" || exit 1
exec python3 -m sellerpilot
