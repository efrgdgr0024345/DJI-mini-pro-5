#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v php >/dev/null && [[ -x /workspace/php/bin/php ]]; then
    export PATH="/workspace/php/bin:$PATH"
fi
if ! php -r 'exit(class_exists("ZipArchive") && class_exists("DOMDocument") ? 0 : 1);'; then
    echo "Install PHP CLI with zip and XML support." >&2
    exit 1
fi
exec "${WORKER_PYTHON:-/usr/bin/python3}" -m desktop "$@"
