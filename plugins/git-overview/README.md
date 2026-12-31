# Git Overview

Requires Git on PATH. The worker groups local changes per repository and reads unified diffs. Ahead counts use the local upstream reference without fetching.

Stage and unstage apply to one whole file. Commit uses the selected repository's existing index after confirmation. It runs normal Git hooks and never initiates a push automatically. Push is a separate confirmed action targeting the configured upstream branch, without force. Refresh after modifying the index outside PyDeskTools. The first 500 files and 120,000 bytes per diff are shown. Commit is disabled when files are omitted or conflicts remain.
