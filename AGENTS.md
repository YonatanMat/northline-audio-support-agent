# GitHub workflow

When a user request changes this project, run the relevant checks, commit the completed changes, and push to the current branch on the configured GitHub remote before the final reply. Verify that the remote branch contains the commit. If a push fails, report the local commit and the blocker. Follow any later user instruction to pause publishing or use another branch.

Include the source, tests, documentation and project assets. Keep API keys, local credentials, virtual environments, generated databases and conversation history out of Git. Preserve unrelated user edits when staging changes.
