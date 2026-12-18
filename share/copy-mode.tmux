# Copy mode in hivemux is only for looking back (wheel, drag to copy). It must never trap the person:
# tmux's default keys there open prompts ("(goto line)", "(jump forward)", "(repeat)", search) that look like
# a stopped pane. So no key here opens a prompt: typing (printable keys, Enter, Backspace, and C-r C-s M-1..M-9
# of the emacs table) leaves copy mode and goes to the pane; Esc and C-c just leave. Any other key with no binding
# here (Korean and other non-ASCII, Tab, C-u) does the same through Any; mouse events (mouse_x set) are left alone.
# Wheel, drag-copy, arrows and PageUp/PageDown keep tmux's defaults. Sourced by share/hivemux.tmux;
# tests/test_copy_mode_no_trap.py checks it.

bind -T copy-mode    Space { send-keys -X cancel; send-keys -H 20 }
bind -T copy-mode    '!' { send-keys -X cancel; send-keys -H 21 }
bind -T copy-mode    '"' { send-keys -X cancel; send-keys -H 22 }
bind -T copy-mode    '#' { send-keys -X cancel; send-keys -H 23 }
bind -T copy-mode    '$' { send-keys -X cancel; send-keys -H 24 }
bind -T copy-mode    '%' { send-keys -X cancel; send-keys -H 25 }
bind -T copy-mode    '&' { send-keys -X cancel; send-keys -H 26 }
bind -T copy-mode    "'" { send-keys -X cancel; send-keys -H 27 }
bind -T copy-mode    '(' { send-keys -X cancel; send-keys -H 28 }
bind -T copy-mode    ')' { send-keys -X cancel; send-keys -H 29 }
bind -T copy-mode    '*' { send-keys -X cancel; send-keys -H 2a }
bind -T copy-mode    '+' { send-keys -X cancel; send-keys -H 2b }
bind -T copy-mode    ',' { send-keys -X cancel; send-keys -H 2c }
bind -T copy-mode    '-' { send-keys -X cancel; send-keys -H 2d }
bind -T copy-mode    '.' { send-keys -X cancel; send-keys -H 2e }
bind -T copy-mode    '/' { send-keys -X cancel; send-keys -H 2f }
bind -T copy-mode    '0' { send-keys -X cancel; send-keys -H 30 }
bind -T copy-mode    '1' { send-keys -X cancel; send-keys -H 31 }
bind -T copy-mode    '2' { send-keys -X cancel; send-keys -H 32 }
bind -T copy-mode    '3' { send-keys -X cancel; send-keys -H 33 }
bind -T copy-mode    '4' { send-keys -X cancel; send-keys -H 34 }
bind -T copy-mode    '5' { send-keys -X cancel; send-keys -H 35 }
bind -T copy-mode    '6' { send-keys -X cancel; send-keys -H 36 }
bind -T copy-mode    '7' { send-keys -X cancel; send-keys -H 37 }
bind -T copy-mode    '8' { send-keys -X cancel; send-keys -H 38 }
bind -T copy-mode    '9' { send-keys -X cancel; send-keys -H 39 }
bind -T copy-mode    ':' { send-keys -X cancel; send-keys -H 3a }
bind -T copy-mode    \; { send-keys -X cancel; send-keys -H 3b }
bind -T copy-mode    '<' { send-keys -X cancel; send-keys -H 3c }
bind -T copy-mode    '=' { send-keys -X cancel; send-keys -H 3d }
bind -T copy-mode    '>' { send-keys -X cancel; send-keys -H 3e }
bind -T copy-mode    '?' { send-keys -X cancel; send-keys -H 3f }
bind -T copy-mode    '@' { send-keys -X cancel; send-keys -H 40 }
bind -T copy-mode    'A' { send-keys -X cancel; send-keys -H 41 }
bind -T copy-mode    'B' { send-keys -X cancel; send-keys -H 42 }
bind -T copy-mode    'C' { send-keys -X cancel; send-keys -H 43 }
bind -T copy-mode    'D' { send-keys -X cancel; send-keys -H 44 }
bind -T copy-mode    'E' { send-keys -X cancel; send-keys -H 45 }
bind -T copy-mode    'F' { send-keys -X cancel; send-keys -H 46 }
bind -T copy-mode    'G' { send-keys -X cancel; send-keys -H 47 }
bind -T copy-mode    'H' { send-keys -X cancel; send-keys -H 48 }
bind -T copy-mode    'I' { send-keys -X cancel; send-keys -H 49 }
bind -T copy-mode    'J' { send-keys -X cancel; send-keys -H 4a }
bind -T copy-mode    'K' { send-keys -X cancel; send-keys -H 4b }
bind -T copy-mode    'L' { send-keys -X cancel; send-keys -H 4c }
bind -T copy-mode    'M' { send-keys -X cancel; send-keys -H 4d }
bind -T copy-mode    'N' { send-keys -X cancel; send-keys -H 4e }
bind -T copy-mode    'O' { send-keys -X cancel; send-keys -H 4f }
bind -T copy-mode    'P' { send-keys -X cancel; send-keys -H 50 }
bind -T copy-mode    'Q' { send-keys -X cancel; send-keys -H 51 }
bind -T copy-mode    'R' { send-keys -X cancel; send-keys -H 52 }
bind -T copy-mode    'S' { send-keys -X cancel; send-keys -H 53 }
bind -T copy-mode    'T' { send-keys -X cancel; send-keys -H 54 }
bind -T copy-mode    'U' { send-keys -X cancel; send-keys -H 55 }
bind -T copy-mode    'V' { send-keys -X cancel; send-keys -H 56 }
bind -T copy-mode    'W' { send-keys -X cancel; send-keys -H 57 }
bind -T copy-mode    'X' { send-keys -X cancel; send-keys -H 58 }
bind -T copy-mode    'Y' { send-keys -X cancel; send-keys -H 59 }
bind -T copy-mode    'Z' { send-keys -X cancel; send-keys -H 5a }
bind -T copy-mode    '[' { send-keys -X cancel; send-keys -H 5b }
bind -T copy-mode    '\' { send-keys -X cancel; send-keys -H 5c }
bind -T copy-mode    ']' { send-keys -X cancel; send-keys -H 5d }
bind -T copy-mode    '^' { send-keys -X cancel; send-keys -H 5e }
bind -T copy-mode    '_' { send-keys -X cancel; send-keys -H 5f }
bind -T copy-mode    '`' { send-keys -X cancel; send-keys -H 60 }
bind -T copy-mode    'a' { send-keys -X cancel; send-keys -H 61 }
bind -T copy-mode    'b' { send-keys -X cancel; send-keys -H 62 }
bind -T copy-mode    'c' { send-keys -X cancel; send-keys -H 63 }
bind -T copy-mode    'd' { send-keys -X cancel; send-keys -H 64 }
bind -T copy-mode    'e' { send-keys -X cancel; send-keys -H 65 }
bind -T copy-mode    'f' { send-keys -X cancel; send-keys -H 66 }
bind -T copy-mode    'g' { send-keys -X cancel; send-keys -H 67 }
bind -T copy-mode    'h' { send-keys -X cancel; send-keys -H 68 }
bind -T copy-mode    'i' { send-keys -X cancel; send-keys -H 69 }
bind -T copy-mode    'j' { send-keys -X cancel; send-keys -H 6a }
bind -T copy-mode    'k' { send-keys -X cancel; send-keys -H 6b }
bind -T copy-mode    'l' { send-keys -X cancel; send-keys -H 6c }
bind -T copy-mode    'm' { send-keys -X cancel; send-keys -H 6d }
bind -T copy-mode    'n' { send-keys -X cancel; send-keys -H 6e }
bind -T copy-mode    'o' { send-keys -X cancel; send-keys -H 6f }
bind -T copy-mode    'p' { send-keys -X cancel; send-keys -H 70 }
bind -T copy-mode    'q' { send-keys -X cancel; send-keys -H 71 }
bind -T copy-mode    'r' { send-keys -X cancel; send-keys -H 72 }
bind -T copy-mode    's' { send-keys -X cancel; send-keys -H 73 }
bind -T copy-mode    't' { send-keys -X cancel; send-keys -H 74 }
bind -T copy-mode    'u' { send-keys -X cancel; send-keys -H 75 }
bind -T copy-mode    'v' { send-keys -X cancel; send-keys -H 76 }
bind -T copy-mode    'w' { send-keys -X cancel; send-keys -H 77 }
bind -T copy-mode    'x' { send-keys -X cancel; send-keys -H 78 }
bind -T copy-mode    'y' { send-keys -X cancel; send-keys -H 79 }
bind -T copy-mode    'z' { send-keys -X cancel; send-keys -H 7a }
bind -T copy-mode    '{' { send-keys -X cancel; send-keys -H 7b }
bind -T copy-mode    '|' { send-keys -X cancel; send-keys -H 7c }
bind -T copy-mode    '}' { send-keys -X cancel; send-keys -H 7d }
bind -T copy-mode    '~' { send-keys -X cancel; send-keys -H 7e }
bind -T copy-mode    Enter { send-keys -X cancel; send-keys -H 0d }
bind -T copy-mode    BSpace { send-keys -X cancel; send-keys -H 7f }
bind -T copy-mode    C-r { send-keys -X cancel; send-keys -H 12 }
bind -T copy-mode    C-s { send-keys -X cancel; send-keys -H 13 }
bind -T copy-mode    M-1 { send-keys -X cancel; send-keys -H 1b 31 }
bind -T copy-mode    M-2 { send-keys -X cancel; send-keys -H 1b 32 }
bind -T copy-mode    M-3 { send-keys -X cancel; send-keys -H 1b 33 }
bind -T copy-mode    M-4 { send-keys -X cancel; send-keys -H 1b 34 }
bind -T copy-mode    M-5 { send-keys -X cancel; send-keys -H 1b 35 }
bind -T copy-mode    M-6 { send-keys -X cancel; send-keys -H 1b 36 }
bind -T copy-mode    M-7 { send-keys -X cancel; send-keys -H 1b 37 }
bind -T copy-mode    M-8 { send-keys -X cancel; send-keys -H 1b 38 }
bind -T copy-mode    M-9 { send-keys -X cancel; send-keys -H 1b 39 }
bind -T copy-mode    Escape send-keys -X cancel
bind -T copy-mode    C-c send-keys -X cancel
bind -T copy-mode    Any { if -F "#{!=:#{mouse_x},}" {} { send-keys -X cancel; send-keys } }
bind -T copy-mode-vi Space { send-keys -X cancel; send-keys -H 20 }
bind -T copy-mode-vi '!' { send-keys -X cancel; send-keys -H 21 }
bind -T copy-mode-vi '"' { send-keys -X cancel; send-keys -H 22 }
bind -T copy-mode-vi '#' { send-keys -X cancel; send-keys -H 23 }
bind -T copy-mode-vi '$' { send-keys -X cancel; send-keys -H 24 }
bind -T copy-mode-vi '%' { send-keys -X cancel; send-keys -H 25 }
bind -T copy-mode-vi '&' { send-keys -X cancel; send-keys -H 26 }
bind -T copy-mode-vi "'" { send-keys -X cancel; send-keys -H 27 }
bind -T copy-mode-vi '(' { send-keys -X cancel; send-keys -H 28 }
bind -T copy-mode-vi ')' { send-keys -X cancel; send-keys -H 29 }
bind -T copy-mode-vi '*' { send-keys -X cancel; send-keys -H 2a }
bind -T copy-mode-vi '+' { send-keys -X cancel; send-keys -H 2b }
bind -T copy-mode-vi ',' { send-keys -X cancel; send-keys -H 2c }
bind -T copy-mode-vi '-' { send-keys -X cancel; send-keys -H 2d }
bind -T copy-mode-vi '.' { send-keys -X cancel; send-keys -H 2e }
bind -T copy-mode-vi '/' { send-keys -X cancel; send-keys -H 2f }
bind -T copy-mode-vi '0' { send-keys -X cancel; send-keys -H 30 }
bind -T copy-mode-vi '1' { send-keys -X cancel; send-keys -H 31 }
bind -T copy-mode-vi '2' { send-keys -X cancel; send-keys -H 32 }
bind -T copy-mode-vi '3' { send-keys -X cancel; send-keys -H 33 }
bind -T copy-mode-vi '4' { send-keys -X cancel; send-keys -H 34 }
bind -T copy-mode-vi '5' { send-keys -X cancel; send-keys -H 35 }
bind -T copy-mode-vi '6' { send-keys -X cancel; send-keys -H 36 }
bind -T copy-mode-vi '7' { send-keys -X cancel; send-keys -H 37 }
bind -T copy-mode-vi '8' { send-keys -X cancel; send-keys -H 38 }
bind -T copy-mode-vi '9' { send-keys -X cancel; send-keys -H 39 }
bind -T copy-mode-vi ':' { send-keys -X cancel; send-keys -H 3a }
bind -T copy-mode-vi \; { send-keys -X cancel; send-keys -H 3b }
bind -T copy-mode-vi '<' { send-keys -X cancel; send-keys -H 3c }
bind -T copy-mode-vi '=' { send-keys -X cancel; send-keys -H 3d }
bind -T copy-mode-vi '>' { send-keys -X cancel; send-keys -H 3e }
bind -T copy-mode-vi '?' { send-keys -X cancel; send-keys -H 3f }
bind -T copy-mode-vi '@' { send-keys -X cancel; send-keys -H 40 }
bind -T copy-mode-vi 'A' { send-keys -X cancel; send-keys -H 41 }
bind -T copy-mode-vi 'B' { send-keys -X cancel; send-keys -H 42 }
bind -T copy-mode-vi 'C' { send-keys -X cancel; send-keys -H 43 }
bind -T copy-mode-vi 'D' { send-keys -X cancel; send-keys -H 44 }
bind -T copy-mode-vi 'E' { send-keys -X cancel; send-keys -H 45 }
bind -T copy-mode-vi 'F' { send-keys -X cancel; send-keys -H 46 }
bind -T copy-mode-vi 'G' { send-keys -X cancel; send-keys -H 47 }
bind -T copy-mode-vi 'H' { send-keys -X cancel; send-keys -H 48 }
bind -T copy-mode-vi 'I' { send-keys -X cancel; send-keys -H 49 }
bind -T copy-mode-vi 'J' { send-keys -X cancel; send-keys -H 4a }
bind -T copy-mode-vi 'K' { send-keys -X cancel; send-keys -H 4b }
bind -T copy-mode-vi 'L' { send-keys -X cancel; send-keys -H 4c }
bind -T copy-mode-vi 'M' { send-keys -X cancel; send-keys -H 4d }
bind -T copy-mode-vi 'N' { send-keys -X cancel; send-keys -H 4e }
bind -T copy-mode-vi 'O' { send-keys -X cancel; send-keys -H 4f }
bind -T copy-mode-vi 'P' { send-keys -X cancel; send-keys -H 50 }
bind -T copy-mode-vi 'Q' { send-keys -X cancel; send-keys -H 51 }
bind -T copy-mode-vi 'R' { send-keys -X cancel; send-keys -H 52 }
bind -T copy-mode-vi 'S' { send-keys -X cancel; send-keys -H 53 }
bind -T copy-mode-vi 'T' { send-keys -X cancel; send-keys -H 54 }
bind -T copy-mode-vi 'U' { send-keys -X cancel; send-keys -H 55 }
bind -T copy-mode-vi 'V' { send-keys -X cancel; send-keys -H 56 }
bind -T copy-mode-vi 'W' { send-keys -X cancel; send-keys -H 57 }
bind -T copy-mode-vi 'X' { send-keys -X cancel; send-keys -H 58 }
bind -T copy-mode-vi 'Y' { send-keys -X cancel; send-keys -H 59 }
bind -T copy-mode-vi 'Z' { send-keys -X cancel; send-keys -H 5a }
bind -T copy-mode-vi '[' { send-keys -X cancel; send-keys -H 5b }
bind -T copy-mode-vi '\' { send-keys -X cancel; send-keys -H 5c }
bind -T copy-mode-vi ']' { send-keys -X cancel; send-keys -H 5d }
bind -T copy-mode-vi '^' { send-keys -X cancel; send-keys -H 5e }
bind -T copy-mode-vi '_' { send-keys -X cancel; send-keys -H 5f }
bind -T copy-mode-vi '`' { send-keys -X cancel; send-keys -H 60 }
bind -T copy-mode-vi 'a' { send-keys -X cancel; send-keys -H 61 }
bind -T copy-mode-vi 'b' { send-keys -X cancel; send-keys -H 62 }
bind -T copy-mode-vi 'c' { send-keys -X cancel; send-keys -H 63 }
bind -T copy-mode-vi 'd' { send-keys -X cancel; send-keys -H 64 }
bind -T copy-mode-vi 'e' { send-keys -X cancel; send-keys -H 65 }
bind -T copy-mode-vi 'f' { send-keys -X cancel; send-keys -H 66 }
bind -T copy-mode-vi 'g' { send-keys -X cancel; send-keys -H 67 }
bind -T copy-mode-vi 'h' { send-keys -X cancel; send-keys -H 68 }
bind -T copy-mode-vi 'i' { send-keys -X cancel; send-keys -H 69 }
bind -T copy-mode-vi 'j' { send-keys -X cancel; send-keys -H 6a }
bind -T copy-mode-vi 'k' { send-keys -X cancel; send-keys -H 6b }
bind -T copy-mode-vi 'l' { send-keys -X cancel; send-keys -H 6c }
bind -T copy-mode-vi 'm' { send-keys -X cancel; send-keys -H 6d }
bind -T copy-mode-vi 'n' { send-keys -X cancel; send-keys -H 6e }
bind -T copy-mode-vi 'o' { send-keys -X cancel; send-keys -H 6f }
bind -T copy-mode-vi 'p' { send-keys -X cancel; send-keys -H 70 }
bind -T copy-mode-vi 'q' { send-keys -X cancel; send-keys -H 71 }
bind -T copy-mode-vi 'r' { send-keys -X cancel; send-keys -H 72 }
bind -T copy-mode-vi 's' { send-keys -X cancel; send-keys -H 73 }
bind -T copy-mode-vi 't' { send-keys -X cancel; send-keys -H 74 }
bind -T copy-mode-vi 'u' { send-keys -X cancel; send-keys -H 75 }
bind -T copy-mode-vi 'v' { send-keys -X cancel; send-keys -H 76 }
bind -T copy-mode-vi 'w' { send-keys -X cancel; send-keys -H 77 }
bind -T copy-mode-vi 'x' { send-keys -X cancel; send-keys -H 78 }
bind -T copy-mode-vi 'y' { send-keys -X cancel; send-keys -H 79 }
bind -T copy-mode-vi 'z' { send-keys -X cancel; send-keys -H 7a }
bind -T copy-mode-vi '{' { send-keys -X cancel; send-keys -H 7b }
bind -T copy-mode-vi '|' { send-keys -X cancel; send-keys -H 7c }
bind -T copy-mode-vi '}' { send-keys -X cancel; send-keys -H 7d }
bind -T copy-mode-vi '~' { send-keys -X cancel; send-keys -H 7e }
bind -T copy-mode-vi Enter { send-keys -X cancel; send-keys -H 0d }
bind -T copy-mode-vi BSpace { send-keys -X cancel; send-keys -H 7f }
bind -T copy-mode-vi Escape send-keys -X cancel
bind -T copy-mode-vi C-c send-keys -X cancel
bind -T copy-mode-vi Any { if -F "#{!=:#{mouse_x},}" {} { send-keys -X cancel; send-keys } }
