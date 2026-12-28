# Shared MPLab Database

**Drafted by:** Group 6 · **Agreed with:** Group 4 · **Used in deployment by:** Group 10

MPLab keeps all stored data (questions, test cases, submissions and assessment results) in **one SQLite file**. `init_db.py` creates every group's tables in that file.

## Where the file is

Every service finds the file through one environment variable:

| Where | `MPLAB_DB` |
| --- | --- |
| Faculty VM | `/srv/mplab/data/mplab.db` |
| Local development | not set: defaults to `mplab.db` in the repository root |

The file is never committed: `*.db` is in the root `.gitignore`.

## Create or update the database

From the repository root:

```bash
python3 database/init_db.py            # create or update the tables
python3 database/init_db.py --check    # check every group's tables exist (exit 1 if not)
```

Run it once before starting the services, and again whenever a group adds a table. It is safe to rerun: existing tables and data are never changed.

## Who owns which tables

| Group | Tables | Created by |
| --- | --- | --- |
| Group 4 (questions) | `Questions`, `Test_Cases` | `services/lecturer/question_storage.py` (`QuestionStorage.init_db()`) |
| Group 6 (submissions) | `submissions`, `submission_results` | `services/submissions/schema.sql` |

## Rules

1. **Write only to your own tables.** To use another group's data, call their code or API (for example Group 4's `QuestionStorage.get_question()`), never their tables directly.
2. **No foreign keys between groups' tables.** Each group checks the IDs it receives (for example, Group 6 checks a question exists before saving a submission).
3. **Questions that have submissions are archived, not deleted,** so old submissions keep a valid question.
4. **Read the location from `MPLAB_DB`.** Don't create a separate database file per service.
5. **Tests never use the shared file.** Always pass a temporary path or `":memory:"`.
6. **Turn on foreign keys on every connection** (`PRAGMA foreign_keys = ON`) if your own tables link to each other.

## Adding your group's tables

1. Put your `CREATE TABLE IF NOT EXISTS ...` statements in a `schema.sql` in your service folder.
2. Add it to `SQL_SCHEMAS` in `init_db.py`. If your service creates its tables in code instead, add their names to `CODE_TABLES` so `--check` expects them.
3. Open a PR; Group 6 and Group 10 review.

## Deployment (Group 10)

1. Pull the latest code.
2. Set `MPLAB_DB` for every service (systemd `Environment=` or the shell profile).
3. Run `python3 database/init_db.py`.
4. Start the controller and the services.
5. Back up the file regularly, e.g. `sqlite3 "$MPLAB_DB" ".backup '/srv/mplab/backups/mplab-$(date +%F).db'"`.
