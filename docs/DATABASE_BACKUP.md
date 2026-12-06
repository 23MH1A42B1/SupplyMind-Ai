# SupplyMind AI — PostgreSQL Backup & Recovery Strategy

## 1. Automated Logical Backups (`pg_dump`)
Run daily compressed logical backups including `pgvector` schema and data:

```bash
pg_dump -Fc -U "$POSTGRES_USER" -h "$POSTGRES_HOST" "$POSTGRES_DB" > "supplymind_$(date +%Y%m%d_%H%M%S).dump"
```

Via Docker Compose:
```bash
docker exec supplymind_postgres pg_dump -Fc -U supplymind supplymind_db > backup.dump
```

## 2. Restore Procedure (`pg_restore`)
Ensure `pgvector` extension is enabled on the target database before restoring:
```bash
psql -U supplymind -d supplymind_db -c "CREATE EXTENSION IF NOT EXISTS vector;"
pg_restore -U supplymind -d supplymind_db --clean --if-exists backup.dump
```

## 3. Object Storage & ML Artifacts
Back up alongside PostgreSQL dumps:
- Uploaded RAG documents: `backend/storage/uploads/`
- Persisted Joblib ML artifacts: `backend/ml_artifacts/`

## 4. Retention & Security
- Encrypt backups at rest (AES-256 / cloud KMS).
- Never store `.env` or JWT secrets inside database backup archives.
- Test restoration quarterly on a staging instance.
