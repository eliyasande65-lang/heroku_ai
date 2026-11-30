#!/bin/sh
exec python3 "$(dirname "$0")/fake_llama_server.py" "$@"
