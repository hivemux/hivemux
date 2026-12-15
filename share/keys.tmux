# hivemux recommended keys (optional; hivemux setup asks before adding it)
#
# Claude Code uses Ctrl+B for background tasks, so the prefix moves to Ctrl+A.
set -g prefix C-a
unbind C-b
bind C-a send-prefix

# splits and new windows keep the current directory
bind | split-window -h -c "#{pane_current_path}"
bind - split-window -v -c "#{pane_current_path}"
bind c new-window -c "#{pane_current_path}"
bind r source-file ~/.tmux.conf \; display "tmux.conf reloaded"

# Scrollback costs memory per line, most in a wide Claude pane (about 1.8 KB a line): 100000 lines of them filled the server to
# 4 GB. Claude keeps its own conversation, so a short scrollback loses nothing; bin/hivemux-panes save trims the panes
# made under an older, larger limit / 스크롤백은 줄마다 메모리를 쓰고, 폭이 넓은 Claude 칸이 가장 많이 쓴다 (한 줄에 약 1.8KB):
# 10만 줄이 차서 서버가 4GB 가 됐다. Claude 는 대화를 따로 가지고 있어 짧아도 잃는 것이 없다. 예전의 더 큰 한도로 만든 칸은
# bin/hivemux-panes save 가 줄인다
set -g history-limit 5000
set -g set-titles on
set -g set-titles-string "#S / #W"
set -g base-index 1
setw -g pane-base-index 1
set -g renumber-windows on
setw -g monitor-bell on
set -g bell-action other
