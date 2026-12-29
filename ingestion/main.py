import io
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from google.cloud import bigquery, storage

from ingestion.bg_schemas import LOG_TABLE_NAME, ensure_bigquery_objects
from ingestion.schema_loader import load_schema_config

LOGGER = logging.getLogger(__name__)
SUPPORTED_EXTENSIONS = {".json", ".jsonl", ".ndjson"}


def parse_json_records(content: bytes) -> list[dict[str, Any]]:
    text = content.decode("utf-8-sig")
    if not text.strip():
        return []

    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        decoder = json.JSONDecoder()
        payload = []
        position = 0
        while position < len(text):
            while position < len(text) and text[position].isspace():
                position += 1
            if position == len(text):
                break
            record, position = decoder.raw_decode(text, position)
            payload.append(record)

    if isinstance(payload, dict):
        for wrapper in ("records", "data"):
            if isinstance(payload.get(wrapper), list):
                payload = payload[wrapper]
                break
        else:
            payload = [payload]

    if not isinstance(payload, list) or any(not isinstance(row, dict) for row in payload):
        raise ValueError("O arquivo precisa conter um objeto, uma lista de objetos ou JSONL.")
    return payload


def validate_records(
    records: list[dict[str, Any]], schema: list[bigquery.SchemaField]
) -> None:
    allowed_columns = {field.name for field in schema}
    for row_number, record in enumerate(records, start=1):
        unknown_columns = set(record) - allowed_columns
        if unknown_columns:
            columns = ", ".join(sorted(unknown_columns))
            raise ValueError(f"Colunas não definidas no YAML na linha {row_number}: {columns}")


def write_log(
    client: bigquery.Client,
    dataset_id: str,
    source_file: str,
    table_name: str,
    status: str,
    rows_processed: int,
    error_message: str | None = None,
) -> None:
    row = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source_file": source_file,
        "table_name": table_name,
        "status": status,
        "rows_processed": rows_processed,
        "error_message": error_message,
    }
    errors = client.insert_rows_json(
        f"{client.project}.{dataset_id}.{LOG_TABLE_NAME}", [row]
    )
    if errors:
        raise RuntimeError(f"Falha ao gravar log no BigQuery: {errors}")


def move_to_processed(
    bucket: storage.Bucket,
    blob: storage.Blob,
    raw_prefix: str,
    processed_prefix: str,
) -> None:
    raw_root = raw_prefix.strip("/")
    processed_root = processed_prefix.strip("/")
    relative_name = blob.name[len(raw_root) + 1 :] if raw_root else blob.name
    processed_name = f"{processed_root}/{relative_name}" if processed_root else relative_name

    bucket.copy_blob(blob, bucket, processed_name)
    blob.delete()


def ingest_files(
    bucket_name: str,
    schema_path: Path,
    dataset_id: str | None = None,
    raw_prefix: str = "raw",
    processed_prefix: str = "processed",
) -> int:
    config = load_schema_config(schema_path)
    destination_dataset = dataset_id or config["domain"]
    storage_client = storage.Client()
    bigquery_client = bigquery.Client()
    bucket = storage_client.bucket(bucket_name)
    table_schemas = ensure_bigquery_objects(
        bigquery_client, destination_dataset, config["tables"]
    )

    failure_messages = []
    files_processed = 0
    raw_root = raw_prefix.strip("/")

    for table_name, schema in table_schemas.items():
        prefix_parts = [part for part in (raw_root, config["domain"], table_name) if part]
        source_prefix = "/".join(prefix_parts) + "/"
        for blob in storage_client.list_blobs(bucket, prefix=source_prefix):
            if Path(blob.name).suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue

            rows_processed = 0
            try:
                records = parse_json_records(blob.download_as_bytes())
                validate_records(records, schema)
                if records:
                    job_config = bigquery.LoadJobConfig(
                        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
                        schema=schema,
                        write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
                    )
                    payload = "\n".join(
                        json.dumps(record, ensure_ascii=False) for record in records
                    )
                    job = bigquery_client.load_table_from_file(
                        io.BytesIO(payload.encode("utf-8")),
                        f"{bigquery_client.project}.{destination_dataset}.{table_name}",
                        job_config=job_config,
                        rewind=True,
                    )
                    job.result()
                    rows_processed = len(records)

                move_to_processed(bucket, blob, raw_root, processed_prefix)
                write_log(
                    bigquery_client,
                    destination_dataset,
                    blob.name,
                    table_name,
                    "SUCCESS",
                    rows_processed,
                )
                files_processed += 1
                LOGGER.info("Arquivo processado: gs://%s/%s", bucket_name, blob.name)
            except Exception as error:
                message = f"{blob.name}: {error}"
                failure_messages.append(message)
                LOGGER.exception("Falha ao ingerir gs://%s/%s", bucket_name, blob.name)
                write_log(
                    bigquery_client,
                    destination_dataset,
                    blob.name,
                    table_name,
                    "ERROR",
                    rows_processed,
                    str(error),
                )

    if failure_messages:
        raise RuntimeError(
            f"{len(failure_messages)} arquivo(s) falharam: "
            + "; ".join(failure_messages)
        )
    return files_processed


def main() -> None:
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    bucket_name = os.environ["GCS_BUCKET"]
    schema_path = Path(
        os.getenv(
            "SCHEMA_PATH",
            str(Path(__file__).with_name("gestao_manutencao_industrial_schema.yaml")),
        )
    )
    files_processed = ingest_files(
        bucket_name=bucket_name,
        schema_path=schema_path,
        dataset_id=os.getenv("BQ_DATASET"),
        raw_prefix=os.getenv("RAW_PREFIX", "raw"),
        processed_prefix=os.getenv("PROCESSED_PREFIX", "processed"),
    )
    LOGGER.info("Ingestão concluída. Arquivos processados: %s", files_processed)


if __name__ == "__main__":
    main()
