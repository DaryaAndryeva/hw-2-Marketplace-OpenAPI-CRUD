#!/usr/bin/env bash
# Регенерирует Python-FastAPI server stubs (контроллеры + DTO) из openapi/openapi.yaml.
# Полностью воспроизводимо одной командой, не требует ничего, кроме Docker.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

OPENAPI_GENERATOR_VERSION="${OPENAPI_GENERATOR_VERSION:-v7.10.0}"

echo ">> openapi-generator-cli ${OPENAPI_GENERATOR_VERSION}: генерация python-fastapi"
docker run --rm \
    -u "$(id -u):$(id -g)" \
    -v "${ROOT}/openapi:/openapi:ro" \
    -v "${TMP}:/out" \
    "openapitools/openapi-generator-cli:${OPENAPI_GENERATOR_VERSION}" \
    generate \
        --input-spec /openapi/openapi.yaml \
        --generator-name python-fastapi \
        --output /out \
        --package-name openapi_server \
        --skip-validate-spec \
        > /dev/null

GENERATED_SRC="${TMP}/src/openapi_server"
if [[ ! -d "${GENERATED_SRC}" ]]; then
    echo "!! generator did not produce src/openapi_server, see ${TMP}" >&2
    exit 1
fi

DEST="${ROOT}/service/openapi_server"
echo ">> копирую сгенерированный пакет в ${DEST}"
rm -rf "${DEST}"
mkdir -p "${DEST}"
cp -R "${GENERATED_SRC}/." "${DEST}/"

# Патч генератора: python-fastapi v7.x навешивает Field(strict=True) на
# integer query-параметры (page/size). FastAPI достаёт их из query-строки
# как str, а strict-режим Pydantic запрещает str->int coercion -> 422.
# Детерминированно снимаем strict=True в роутерах (min/max/ge/le остаются).
echo ">> патчу strict=True в apis/ (workaround query-param coercion)"
find "${DEST}/apis" -name '*.py' -print0 | xargs -0 sed -i.bak \
    -e 's/strict=True, //g' \
    -e 's/, strict=True//g' \
    -e 's/strict=True//g'
find "${DEST}/apis" -name '*.py.bak' -delete

echo ">> готово: ${DEST} (в .gitignore, перегенерируется командой make generate)"
