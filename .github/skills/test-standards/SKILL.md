---
name: test-standards
description: What to test and how to name tests in Wellspent. Use when writing or reviewing tests.
---

# Test standards

- **Test behaviour** through the API and the screens: what someone can do or see. Each story
  example is one test.
- **Don't test:** SQL text, the Postgres catalog, `pg_stat_activity`, timing or sleeps, or
  test helpers themselves. Check the result, never how the database was asked.
- **Name a test by the behaviour it checks** (`test_a_deleted_account_is_not_listed`), never
  by a story or issue number.
- **Use made-up data** only. A money number is checked against its [reference
  pack](../reference-packs/SKILL.md).
- Write the test that would have caught a bug you fixed.
