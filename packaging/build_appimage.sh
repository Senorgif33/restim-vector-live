#!/usr/bin/env bash
# Build Vector1A-<version>-x86_64.AppImage via PyInstaller onedir + appimagetool.
set -euo pipefail

PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${PROJECT}"

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "AppImage build requires Linux." >&2
  exit 1
fi

VERSION="$(python3 -c "import pathlib,re; t=pathlib.Path('vector1a/__init__.py').read_text(); print(re.search(r'__version__ = \"(.+)\"', t).group(1))")"
NAME="Vector1A-${VERSION}"
DIST="${PROJECT}/dist-appimage"
WORK="${PROJECT}/build/pyinstaller-linux"
SPEC="${PROJECT}/build"
APPDIR="${DIST}/${NAME}.AppDir"
ENTRY="${PROJECT}/packaging/linux_entry.py"
OUT_APPIMAGE="${PROJECT}/dist/${NAME}-x86_64.AppImage"

PYTHON="${PROJECT}/.venv/bin/python"
if [[ ! -x "${PYTHON}" ]]; then
  PYTHON="$(command -v python3)"
fi

echo "==> Using ${PYTHON}"
"${PYTHON}" -m pip install -q -U "pip" "wheel"
"${PYTHON}" -m pip install -q -e ".[preview]" "pyinstaller>=6,<7"

# Icon (generated; no asset checkout required)
"${PYTHON}" "${PROJECT}/packaging/make_icon.py"

rm -rf "${DIST}" "${WORK}"
mkdir -p "${DIST}" "${WORK}" "${SPEC}" "${PROJECT}/dist"

echo "==> PyInstaller onedir"
"${PYTHON}" -m PyInstaller \
  --noconfirm --clean --onedir --windowed \
  --name Vector1A \
  --distpath "${DIST}" \
  --workpath "${WORK}" \
  --specpath "${SPEC}" \
  --paths "${PROJECT}" \
  --collect-all bleak \
  --collect-all tkinter \
  --hidden-import PIL \
  --add-data "${PROJECT}/vector1a/event_definitions.yml:vector1a" \
  --add-data "${PROJECT}/vector1a/director_event_allowlist.yml:vector1a" \
  --add-data "${PROJECT}/vector1a/app_icon.png:vector1a" \
  --add-data "${PROJECT}/vector1a/vacuglide_three_minute_example.json:vector1a" \
  "${ENTRY}"

STAGE="${DIST}/Vector1A"
if [[ ! -x "${STAGE}/Vector1A" ]]; then
  echo "PyInstaller did not produce ${STAGE}/Vector1A" >&2
  exit 1
fi

echo "==> Stage AppDir"
rm -rf "${APPDIR}"
mkdir -p "${APPDIR}/usr/bin" "${APPDIR}/usr/share/applications" "${APPDIR}/usr/share/icons/hicolor/256x256/apps"
cp -a "${STAGE}" "${APPDIR}/usr/bin/Vector1A"
install -m 0755 "${PROJECT}/packaging/AppRun" "${APPDIR}/AppRun"
install -m 0644 "${PROJECT}/packaging/vector1a.desktop" "${APPDIR}/vector1a.desktop"
install -m 0644 "${PROJECT}/packaging/vector1a.desktop" "${APPDIR}/usr/share/applications/vector1a.desktop"
install -m 0644 "${PROJECT}/packaging/vector1a.png" "${APPDIR}/vector1a.png"
install -m 0644 "${PROJECT}/packaging/vector1a.png" "${APPDIR}/usr/share/icons/hicolor/256x256/apps/vector1a.png"

# Docs next to binary for discoverability inside the image
for f in README.md LICENSE THIRD_PARTY_NOTICES.md HOWL-SETUP.md CIVET_PRESSURE.md; do
  if [[ -f "${PROJECT}/${f}" ]]; then
    cp -a "${PROJECT}/${f}" "${APPDIR}/usr/bin/Vector1A/"
  fi
done

# Locate or fetch appimagetool
APPIMAGETOOL="$(command -v appimagetool || true)"
TOOL_DIR="${PROJECT}/build/tools"
mkdir -p "${TOOL_DIR}"
if [[ -z "${APPIMAGETOOL}" ]]; then
  CACHED="${TOOL_DIR}/appimagetool-x86_64.AppImage"
  if [[ ! -x "${CACHED}" ]]; then
    echo "==> Download appimagetool"
    curl -fsSL -o "${CACHED}" \
      "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
    chmod +x "${CACHED}"
  fi
  APPIMAGETOOL="${CACHED}"
fi

echo "==> appimagetool -> ${OUT_APPIMAGE}"
# ARCH required for some hosts; extract/run without FUSE when needed
export ARCH=x86_64
if ! "${APPIMAGETOOL}" "${APPDIR}" "${OUT_APPIMAGE}"; then
  # Fallback: extract embedded runtime if FUSE unavailable
  echo "appimagetool direct failed; trying --appimage-extract-and-run" >&2
  "${APPIMAGETOOL}" --appimage-extract-and-run "${APPDIR}" "${OUT_APPIMAGE}"
fi

(
  cd "${PROJECT}/dist"
  sha256sum "$(basename "${OUT_APPIMAGE}")" | tee "$(basename "${OUT_APPIMAGE}").sha256"
)

echo "==> Smoke-test AppImage (headless)"
REPORT="$(mktemp)"
cleanup() { rm -f "${REPORT}"; }
trap cleanup EXIT
if command -v xvfb-run >/dev/null 2>&1; then
  xvfb-run -a "${OUT_APPIMAGE}" --smoke-test "${REPORT}"
else
  "${OUT_APPIMAGE}" --smoke-test "${REPORT}" || {
    echo "Smoke-test failed (install xvfb-run if display missing)." >&2
    exit 1
  }
fi
"${PYTHON}" -c "import json,sys; r=json.load(open(sys.argv[1])); assert r.get('ok'); print(r)" "${REPORT}"

echo "Built ${OUT_APPIMAGE}"
