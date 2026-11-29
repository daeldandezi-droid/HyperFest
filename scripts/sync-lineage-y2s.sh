#!/usr/bin/env bash
set -euo pipefail

readonly MANIFEST_URL="https://github.com/LineageOS/android.git"
readonly BRANCH="lineage-24.0"
readonly MIN_CPUS=8
readonly MIN_MEMORY_KIB=$((32 * 1024 * 1024))
readonly MIN_DISK_KIB=$((500 * 1024 * 1024))
readonly PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
readonly ROOT="${1:-$HOME/android/lineage-y2s}"

fail() {
    printf 'error: %s\n' "$*" >&2
    exit 1
}

[[ "$(uname -s)" == "Linux" ]] || fail "Android source sync must run on Linux."
command -v repo >/dev/null 2>&1 || fail "Install Google's repo launcher first."
command -v git >/dev/null 2>&1 || fail "git is required."
command -v python3 >/dev/null 2>&1 || fail "python3 is required."

cpus="$(getconf _NPROCESSORS_ONLN)"
(( cpus >= MIN_CPUS )) || fail "Need at least ${MIN_CPUS} CPUs; found ${cpus}."

memory_kib="$(awk '/MemAvailable:/ { print $2; exit }' /proc/meminfo)"
[[ -n "$memory_kib" ]] || fail "Could not determine available memory."
(( memory_kib >= MIN_MEMORY_KIB )) ||
    fail "Need at least 32 GiB available memory before syncing/building."

mkdir -p "$(dirname "$ROOT")"
disk_kib="$(df -Pk "$(dirname "$ROOT")" | awk 'END { print $4 }')"
(( disk_kib >= MIN_DISK_KIB )) ||
    fail "Need at least 500 GiB free disk space; found $((disk_kib / 1024 / 1024)) GiB."

[[ -f "$PROJECT_ROOT/manifests/y2s-lineage-24.xml" ]] ||
    fail "Missing y2s local manifest: $PROJECT_ROOT/manifests/y2s-lineage-24.xml"

if [[ -e "$ROOT" && ! -d "$ROOT/.repo" ]]; then
    fail "Refusing to initialize over a non-repo directory: $ROOT"
fi

mkdir -p "$ROOT"
cd "$ROOT"
if [[ ! -d .repo ]]; then
    repo init -u "$MANIFEST_URL" -b "$BRANCH" --git-lfs
fi

mkdir -p .repo/local_manifests
install -m 0644 "$PROJECT_ROOT/manifests/y2s-lineage-24.xml" \
    .repo/local_manifests/y2s.xml

repo sync -c --no-clone-bundle --no-tags -j"$cpus"
python3 "$PROJECT_ROOT/tools/integrate_hyperfest_y2s.py" "$ROOT"

printf '\nSource sync complete at %s\n' "$ROOT"
printf 'HyperFest product target is prepared. Extract proprietary blobs from a matching y2s device/base before building.\n'
