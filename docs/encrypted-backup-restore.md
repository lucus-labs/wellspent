# Encrypted backup and restore

## Status

This is a standalone, independently prioritized Phase 0-adjacent feature. It is not implemented, scheduled, or an acceptance requirement for Phase 0. SEC-10 database isolation remains mandatory in Phase 0; this feature covers encrypted data backup and restore only.

## Problem

A household needs a recoverable copy of its database and uploaded data that remains confidential while stored and in transit. A successful recovery must restore a known-good application state without exposing secrets or financial values in logs or operator procedures.

## Scope

### In scope

- User-initiated and documented operator-triggered backup
- Encryption for data at rest and integrity verification
- Restore into a clean or compatible database, with migration coordination
- Key rotation and recovery procedures
- Retention, deletion and partial-failure behavior
- Acceptance tests for backup, restore and corrupt/incomplete backup rejection
- Deployment documentation and operator evidence

### Out of scope

- A destination choice
- A third-party service subscription
- Automatic replication or high availability
- Cloud or local destination implementation
- This feature is not considered complete merely because a database dump command exists

## Priority and sequencing

The owner must independently evaluate priority, cost and recovery objectives before implementation. Candidate schedule inputs are recovery point objective, recovery time objective, household availability requirements, destination cost and key-management burden.

No implementation sequence or target date is defined by this document.

## Unresolved decisions

These decisions are intentionally not assumed:

- **Destination:** local volume, removable media, a storage service or another mechanism
- **Custodian and access:** who can create, retrieve and restore backups
- **Key source:** hardware-backed key, password-derived key, secret manager or other mechanism
- **Key distribution:** how an authorized operator obtains the key outside normal application availability
- **Key lifecycle:** rotation, revocation, old-key retention and lost-key recovery
- **Retention:** retention period, counts and deletion verification
- **Database scope:** database only, database plus uploads/configuration, or other application state
- **Restore environment:** same host, replacement host or disaster-recovery environment

Until destination and key management are approved, do not place backup credentials or keys in repository files, images, environment variables or logs.

## Security requirements

- Backups must use authenticated encryption and bind integrity to the backup format.
- The application and database must use separate, least-privilege identities for backup operations.
- Encrypting a dump is required; database transport or volume encryption alone is not sufficient evidence of backup confidentiality.
- Keys must not be written to the backup artifact and must be managed independently of the encrypted data.
- Restore must require explicit authorization and must reject an invalid, wrong-key, truncated or tampered artifact.
- Backup and restore logs must not contain credentials, private keys, financial values or sensitive application values.
- Restore must preserve referential integrity and schema compatibility, and must run the appropriate migration plan where supported.
- Deleting a source backup must not imply that remote or snapshot copies are deleted; retention scope must be explicit.

## Acceptance criteria

The feature is not accepted until all applicable checks pass:

1. A backup can be created in a clean deployment using the approved destination.
2. The artifact is encrypted and its integrity can be verified independently of application runtime state.
3. A restore into an isolated, compatible database recreates all household, security and configuration state needed to sign in and resume operations.
4. Restore succeeds from a known clean backup and does not expose plaintext in application, proxy or container logs.
5. Wrong key, wrong destination credentials, truncation, tampering and unsupported format are rejected with safe operator errors.
6. Restore does not restore stale authorization more broadly than documented, and account/household status remains enforceable.
7. Key rotation has a tested procedure that does not destroy access to retained backups without an explicit documented loss/recovery plan.
8. Retention and deletion behave as configured and are verified against the actual destination.
9. Failure injection covers network interruption, disk exhaustion, partial write and interrupted restore.
10. An operator runbook records prerequisites, evidence collection, rollback and recovery steps without embedding secrets.
11. Automated tests cover restore, but an actual operator restore against the approved destination is also performed and recorded.

## Dependencies

- Finalized database and household security schema
- A database migration and restore strategy
- An approved destination and credential mechanism
- An approved key-management and key-recovery mechanism
- Operational logging and monitoring that exclude secrets and financial values
- Clear recovery objectives and retention rules
