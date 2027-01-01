# GitHub Issues

Every project task requires a GitHub issue, including fixes, documentation, testing and maintenance.

1. Before doing any work, find the matching issue or create one. Post a start comment describing the scope and planned verification.
2. If the scope expands beyond the issue, find or create the additional issue and post a start comment before taking on that work.
3. When work finishes, post a completion comment with the changes, verification results, remaining limitations and commit link if available. Distinguish local work from published changes.
4. If blocked or partially complete, post progress and remaining work and leave the issue open.

Use gh in the clone. Read tickets with `gh issue view NUMBER --comments` and list work with `gh issue list`. Publish specs and tickets with `gh issue create`. Assign a milestone and triage label. Use native blocking relationships when available. Record verification before closing.

**PRs as a request surface: no.**
