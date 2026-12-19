# TIMELORE AI — Phase 4: Durable Artifact Storage

**Implementation branch:** `feat/durable-job-event-streams`  
**Dependency:** Consolidated engineering PR #40  
**Scope:** Pluggable local and private S3-compatible artifact storage.  
**Status:** Implementation added; CI verification pending.

## 1. Objective

Separate artifact metadata from binary storage so development can use a local volume while production can use a private S3-compatible object store. PostgreSQL remains the source of truth for artifact ownership and metadata; object storage holds the binary content.

## 2. Architecture

```mermaid
flowchart TD
  Client[Authenticated Client] --> API[FastAPI Artifact API]
  API --> Meta[(PostgreSQL Artifact Metadata)]
  API --> Adapter[Artifact Storage Adapter]
  Adapter --> Local[Local Persistent Volume]
  Adapter --> S3[Private S3-Compatible Bucket]
  API --> Stage[Temporary Upload Staging]
  Stage --> Adapter
  Adapter --> Materialize[Temporary Read Materialization]
  Materialize --> Extract[Extraction / Download]
```

## 3. Storage backends

### Local (default)

- `ARTIFACT_STORAGE_BACKEND=local`
- Uses `ARTIFACT_STORAGE_DIR` (Docker default: `/data/artifacts`).
- Writes server-generated UUID keys only.
- Keeps existing local development behavior.

### S3-compatible

- `ARTIFACT_STORAGE_BACKEND=s3`
- Requires `ARTIFACT_S3_BUCKET`; supports region, custom endpoint and key prefix.
- Uses explicit `ARTIFACT_S3_ACCESS_KEY_ID` / `ARTIFACT_S3_SECRET_ACCESS_KEY` when configured, otherwise the standard boto3 credential chain (including workload IAM roles).
- Uploads private objects without a public ACL.
- Sets content type and SHA-256 object metadata.
- Requests server-side encryption using the configured algorithm (default `AES256`).
- Downloads objects to temporary files for extraction and FileResponse delivery; temporary files are removed after use.

## 4. Upload and download sequence

```mermaid
sequenceDiagram
  participant Client
  participant API as Artifact API
  participant DB as PostgreSQL
  participant Store as Storage Adapter
  participant Bucket as S3 / Local Volume

  Client->>API: Multipart upload
  API->>API: Validate filename, type and size
  API->>API: Stage file and calculate SHA-256
  API->>Store: put_file(UUID key, content type, hash)
  Store->>Bucket: Store private binary
  API->>DB: Commit owner-scoped metadata
  DB-->>API: Artifact record
  API-->>Client: Artifact metadata

  Client->>API: Download / extract
  API->>DB: Verify artifact ownership
  API->>Store: materialize(UUID key)
  Store->>Bucket: Read private binary
  Bucket-->>Store: Binary content
  Store-->>API: Temporary/local path
  API-->>Client: FileResponse / extracted text
  API->>API: Clean temporary materialization
```

## 5. Safety and failure behavior

- Object keys are server-generated UUIDs; user filenames are metadata only.
- Storage adapters reject path traversal and malformed keys.
- S3 objects are private; the adapter never assigns a public ACL.
- Uploads are staged, size-limited and SHA-256 hashed before metadata is committed.
- If metadata commit fails after upload, the adapter attempts to remove the staged object.
- Delete removes the binary before deleting metadata; a failed storage delete leaves metadata intact for retry.
- Local and S3 materialization paths are cleaned up appropriately.
- S3 credentials are configuration-only and must never be committed to the repository.
- Provider-side bucket versioning, retention, lifecycle policies, backups and restore drills remain infrastructure responsibilities.

## 6. Verification plan

- Local adapter round-trip and key validation tests.
- S3 adapter tests using a fake client, including metadata, encryption request, no-public-ACL behavior, missing-object handling and cleanup.
- Existing artifact API ownership, upload, download, extraction and delete tests.
- PostgreSQL/SQLite migrations, full Python tests, frontend/gateway builds and Docker Compose image validation.

## 7. Remaining M13 work

This phase provides a durable storage abstraction, not a complete enterprise document lifecycle. Remaining work includes immutable artifact revisions, malware scanning/file signature validation, OCR job integration, generated document artifacts, retention/restore verification and a live S3-compatible staging test with approved credentials.
