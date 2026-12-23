# Provenance, security, and audit
- Verify dataset_id, schema_version, sha256, row_count, synthetic flag, and created_at at load.
- Refuse to serve corrupted or schema-mismatched data.
- Every exported artifact carries dataset_id, dataset_sha256, model_sha256, parameters_sha256, code_version, and generated_at UTC.
- Audit entries are append-only and hash chained.
- Use parameterized SQL, boundary validation, path traversal protection, secret hygiene, and required security scanners.
- Never put PII or secrets in logs, fixtures, exports, or repository history.
