# AGENTS.md — Cre8tiv Maxx standard
- Read local AGENTS.md, README, project status and handover first. Preserve local rules and uncommitted work.
- Confirm target repository, branch, commit, site, database, Bench, installed apps and versions. GitHub does not prove deployment.
- Documentation tasks authorize documentation only: no deployment, migration, build, restart, permission change, real message/invoice transmission or database edits.
- For separately authorized deployments, scope to named site; check shared Bench code/assets/workers/scheduler impact. Stop if isolation cannot be ensured. Back up target database/config/files, verify integrity, document rollback.
- Never change accounts, GL entries, invoices or client data without explicit authorization. Use synthetic test data in isolated environments. Reconcile balances, GL, submissions/cancellations and unaffected sites where relevant.
- Log actual tests: command, environment, commit, expected/actual result, timestamp, evidence and PASS/FAIL/BLOCKED/NOT RUN. Never fabricate results; distinguish historical reports.
- Update PROJECT_STATUS, CHANGELOG, known issues, next action and rollback. Record source and separately verified deployed commit.
- No secrets, credentials, customer records, dumps or internal topology in public repositories. Do not change visibility or access without authorization.
- Use documentation-only PRs when default-branch updates could trigger deployment; never merge automatically or deploy just to update docs.
