#!/bin/bash
# hivemux installer (git based). Homebrew users: brew install hivemux/tap/hivemux && hivemux setup
#   curl -fsSL https://hivemux.dev/install.sh | bash
# Options are passed to "hivemux setup" (e.g. bash -s -- --no-keys).
set -euo pipefail
REPO="${HIVEMUX_REPO:-https://github.com/hivemux/hivemux.git}"
DIR="${HIVEMUX_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/hivemux/src}"
# The newest release tag: what is merged but not released never reaches anyone (none: the default branch)
# 최신 릴리즈 태그: 합쳤지만 아직 내지 않은 것은 누구에게도 가지 않는다 (태그가 없으면 기본 브랜치)
release() { git ls-remote -q --tags --sort=-v:refname "$REPO" 'v*' 2>/dev/null | sed -n 's#.*refs/tags/\(v[0-9][0-9.]*\)$#\1#p' | head -1; }
# all in a function, so a download cut short runs nothing / 모두 함수 안에: 받다가 끊기면 아무것도 실행되지 않는다
main() {
  command -v git >/dev/null || {
    echo "hivemux: git is required (macOS: xcode-select --install; Ubuntu/Debian: sudo apt-get install git;" >&2
    echo "         Fedora: sudo dnf install git; Arch: sudo pacman -S git)" >&2; exit 1; }
  local tag; tag="$(release)"
  if [ -d "$DIR/.git" ]; then
    echo "Updating $DIR"
    if [ -n "$tag" ]; then git -C "$DIR" fetch -q --depth 1 origin tag "$tag" && git -C "$DIR" checkout -q "$tag"
    else git -C "$DIR" pull -q --ff-only; fi
  else
    # only what runs: the README's pictures and videos (docs/) stay on GitHub
    # 실행에 필요한 것만: README 의 그림과 영상(docs/)은 GitHub 에 둔다
    echo "Cloning into $DIR"; mkdir -p "$(dirname "$DIR")"
    git clone -q --depth 1 --filter=blob:none --sparse ${tag:+--branch "$tag"} "$REPO" "$DIR"
    git -C "$DIR" sparse-checkout set bin share examples
  fi
  # curl | bash: stdin is the script, so read answers from the terminal when there is one
  if [ -t 1 ] && { : </dev/tty; } 2>/dev/null; then
    exec "$DIR/bin/hivemux" setup "$@" </dev/tty
  else
    exec "$DIR/bin/hivemux" setup --yes "$@"
  fi
}
main "$@"
