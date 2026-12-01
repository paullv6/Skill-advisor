#!/usr/bin/env bash
set -euo pipefail

ARCHIVE_URL="${SKILL_ADVISOR_ARCHIVE_URL:-https://github.com/paullv6/Skill-advisor/archive/refs/heads/main.tar.gz}"
INSTALL_HOME="${SKILL_ADVISOR_HOME:-${HOME}/.local/share/skill-advisor}"
BIN_DIR="${SKILL_ADVISOR_BIN:-${HOME}/.local/bin}"

# Detect local repo checkout vs piped `curl ... | bash`
SCRIPT_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi

if [ -n "${SCRIPT_DIR}" ] && [ -d "${SCRIPT_DIR}/src/skill_advisor" ]; then
  export PYTHONPATH="${SCRIPT_DIR}/src${PYTHONPATH:+:${PYTHONPATH}}"
  exec python3 -m skill_advisor install "$@"
fi

for cmd in python3 curl tar; do
  if ! command -v "${cmd}" >/dev/null 2>&1; then
    echo "error: '${cmd}' is required to install skill-advisor." >&2
    exit 1
  fi
done

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT

echo "Downloading skill-advisor from ${ARCHIVE_URL}..."
curl -fsSL "${ARCHIVE_URL}" -o "${TMP_DIR}/repo.tar.gz"
tar -xzf "${TMP_DIR}/repo.tar.gz" -C "${TMP_DIR}"

SRC_ROOT="$(find "${TMP_DIR}" -maxdepth 3 -type d -name skill_advisor -path "*/src/skill_advisor" -print -quit || true)"
if [ -z "${SRC_ROOT}" ]; then
  echo "error: could not locate src/skill_advisor inside downloaded archive." >&2
  exit 1
fi
SRC_DIR="$(dirname "${SRC_ROOT}")"

mkdir -p "${INSTALL_HOME}" "${BIN_DIR}"
rm -rf "${INSTALL_HOME}/src"
cp -R "${SRC_DIR}" "${INSTALL_HOME}/src"

cat > "${BIN_DIR}/skill-advisor" <<EOF
#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="${INSTALL_HOME}/src\${PYTHONPATH:+:\${PYTHONPATH}}"
exec python3 -m skill_advisor "\$@"
EOF
chmod +x "${BIN_DIR}/skill-advisor"

if [[ ":${PATH}:" != *":${BIN_DIR}:"* ]]; then
  echo "Note: add ${BIN_DIR} to your PATH to run 'skill-advisor' from anywhere:"
  echo "  export PATH=\"${BIN_DIR}:\$PATH\""
fi

exec "${BIN_DIR}/skill-advisor" install "$@"
