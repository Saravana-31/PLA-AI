# Personal documents and ingestion

The document library accepts private PDF and UTF-8 TXT files from the
authenticated web and Android apps. FastAPI validates and stores each file,
extracts text, chunks it with the configured multilingual E5 tokenizer, creates
normalized 384-dimensional embeddings on CPU, and persists the vectors in
PostgreSQL using pgvector. This milestone does not provide chat, semantic
search, OCR, or public document URLs.

## Supabase setup

Apply the ordered migration
`infrastructure/database/migrations/202612060001_create_personal_documents.sql`
in the Supabase SQL Editor after the profile migration. It enables the pgvector
extension; creates the documents, chunks, and ingestion-jobs tables and indexes;
enables user-scoped RLS; creates the private `personal-documents` bucket; and
adds Storage policies for owner-prefixed object paths.

The migration creates or updates the bucket as private with PDF/TXT MIME types
and a 15 MiB limit. Files are stored at
`{verified_user_id}/{document_id}/{sanitized_filename}`. Do not make this
bucket public. Storage and PostgREST operations use the caller's verified
Supabase access token and public publishable key; no service-role key is used.
The RLS policies are required before document endpoints can read or write data.

## Backend configuration

Copy the added values from `backend/.env.example` into `backend/.env`:

- `DOCUMENT_STORAGE_BUCKET`: private Supabase bucket name.
- `MAX_UPLOAD_SIZE_BYTES`: upload cap (15 MiB by default).
- `STORAGE_TIMEOUT_SECONDS`: upload/delete timeout for Supabase Storage (120
  seconds by default).
- `EMBEDDING_MODEL_NAME`: `intfloat/multilingual-e5-small`.
- `EMBEDDING_DIMENSIONS`: `384`.
- `CHUNK_SIZE_TOKENS`, `CHUNK_OVERLAP_TOKENS`: model-tokenizer chunk settings
  (500 and 80 by default).
- `EMBEDDING_BATCH_SIZE`: CPU inference batch size (16 by default).

Install backend dependencies in the existing virtual environment:

```powershell
python -m pip install -r backend\requirements.txt
```

The first successful ingestion downloads the Sentence Transformers model into
the normal Hugging Face model cache. It is loaded lazily once per backend
process, forced to CPU, normalized for cosine similarity, and receives the
required `passage: ` prefix. The model and tokenizer are not downloaded during
ordinary tests. Initial model load may take time and use several hundred MiB of
RAM; the upload endpoint responds before background embedding work completes.

## API

All document endpoints require `Authorization: Bearer <Supabase access token>`.
Ownership comes from the verified JWT, never from a request field.

| Method   | Path                            | Purpose                                                          |
| -------- | ------------------------------- | ---------------------------------------------------------------- |
| `POST`   | `/api/v1/documents/upload`      | Multipart PDF/TXT upload; returns document ID and status         |
| `GET`    | `/api/v1/documents`             | List the caller's documents                                      |
| `GET`    | `/api/v1/documents/{id}`        | Read the caller's document details                               |
| `GET`    | `/api/v1/documents/{id}/status` | Read current processing status                                   |
| `DELETE` | `/api/v1/documents/{id}`        | Delete the private object and cascade document, chunks, and jobs |

Uploads are limited to 15 MiB by default. Extension, declared MIME type, file
signature/UTF-8 content, and empty content are checked. Identical file hashes
for one user return the existing document rather than duplicating ingestion.
Malformed or encrypted PDFs, unsupported encodings, empty files, and PDFs with
no selectable text fail; scanned PDFs report that OCR is not yet available.

PDF chunk metadata includes `page_numbers`; `page_number` is the primary
citation page. Plain text has no source page number. Chunk indexes and overlap
are based on the configured model tokenizer, not character counts.

## Processing and limitations

The initial worker uses FastAPI `BackgroundTasks`. Status is stored as
`uploaded`, `processing`, `completed`, or `failed`; failures include a safe
message. Reprocessing replaces chunks for that document rather than appending
duplicates. The task runs in the API process: a server restart can interrupt
work, and there is no durable queue or automatic retry. Failed uploads may be
deleted and uploaded again. Add a persistent queue in a later milestone if
durable execution is needed.

The backend buffers at most the configured upload limit for validation and
storage. Model inference is sequential CPU work in bounded batches to avoid
concurrent model loads. The HNSW cosine index is ready for a later retrieval
milestone; no retrieval endpoint is added here.

## Manual verification

After applying the migration and configuring Supabase:

1. Start FastAPI, web, and/or Expo as described in the root README.
2. Sign in, open **Documents**, upload a small PDF with selectable text and a
   UTF-8 TXT file (include Tamil text to verify Unicode handling).
3. Wait for `completed` or inspect the failure message. The first upload may
   spend time downloading/loading the embedding model.
4. Confirm the same documents appear in both clients, then delete a test
   document and verify its object, chunks, and job rows are removed.
5. Verify in Supabase that the bucket is private and all three tables have RLS
   enabled. Test with two users to confirm that neither can see or delete the
   other's records or objects.

Automated tests use synthetic documents and fake tokenizers/embedding models.
They do not apply migrations, contact Supabase, download the real model, or
prove live RLS/Storage policy behavior. A real-model integration test is
optional and requires `PLA_AI_RUN_MODEL_TESTS=1`.
