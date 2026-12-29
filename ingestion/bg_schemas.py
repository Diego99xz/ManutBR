from typing import Any

from google.cloud import bigquery

LOG_TABLE_NAME = "ingestion_logs"

DTYPE_TO_BIGQUERY = {
    "int_seq": bigquery.enums.SqlTypeNames.INT64,
    "int": bigquery.enums.SqlTypeNames.INT64,
    "float": bigquery.enums.SqlTypeNames.FLOAT64,
    "str": bigquery.enums.SqlTypeNames.STRING,
    "text": bigquery.enums.SqlTypeNames.STRING,
    "company": bigquery.enums.SqlTypeNames.STRING,
    "name": bigquery.enums.SqlTypeNames.STRING,
    "email": bigquery.enums.SqlTypeNames.STRING,
    "phone": bigquery.enums.SqlTypeNames.STRING,
    "bothify": bigquery.enums.SqlTypeNames.STRING,
    "date": bigquery.enums.SqlTypeNames.DATE,
    "datetime": bigquery.enums.SqlTypeNames.DATETIME,
    "bool": bigquery.enums.SqlTypeNames.BOOL,
}


def build_bq_schema(table_columns: dict[str, Any]) -> list[bigquery.SchemaField]:
    fields = []
    for column_name, column_config in table_columns.items():
        dtype = column_config.get("dtype", "str")
        if dtype not in DTYPE_TO_BIGQUERY:
            raise ValueError(f"Tipo não suportado para a coluna {column_name}: {dtype}")

        is_key = column_config.get("primary_key") or column_config.get("foreign_key")
        nullable = column_config.get("nullable", 0)
        mode = "REQUIRED" if is_key or not nullable else "NULLABLE"
        fields.append(
            bigquery.SchemaField(
                column_name,
                DTYPE_TO_BIGQUERY[dtype],
                mode=mode,
            )
        )
    return fields


def ensure_bigquery_objects(
    client: bigquery.Client,
    dataset_id: str,
    table_configs: dict[str, Any],
) -> dict[str, list[bigquery.SchemaField]]:
    dataset_ref = client.dataset(dataset_id)
    client.create_dataset(dataset_ref, exists_ok=True)

    schemas = {}
    for table_name, table_config in table_configs.items():
        columns = table_config.get("columns")
        if not isinstance(columns, dict) or not columns:
            raise ValueError(f"A tabela {table_name} precisa definir suas colunas.")
        schema = build_bq_schema(columns)
        table_ref = dataset_ref.table(table_name)
        client.create_table(
            bigquery.Table(table_ref, schema=schema),
            exists_ok=True,
        )
        schemas[table_name] = schema

    log_schema = [
        bigquery.SchemaField("timestamp", "TIMESTAMP", mode="REQUIRED"),
        bigquery.SchemaField("source_file", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("table_name", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("status", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("rows_processed", "INT64", mode="REQUIRED"),
        bigquery.SchemaField("error_message", "STRING", mode="NULLABLE"),
    ]
    client.create_table(
        bigquery.Table(dataset_ref.table(LOG_TABLE_NAME), schema=log_schema),
        exists_ok=True,
    )
    return schemas
