#!/bin/sh
# Linux / Docker için test betiği. Asıl iş scripts/run_tests.py içindedir.
# Kullanım (Docker): docker compose run --rm web sh scripts/run_tests.sh
exec python scripts/run_tests.py
