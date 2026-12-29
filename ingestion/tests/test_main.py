import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from google.cloud import bigquery

from ingestion.bg_schemas import DTYPE_TO_BIGQUERY, build_bq_schema
from ingestion.main import (
    ingest_files,
    parse_json_records,
    validate_records,
)
from ingestion.schema_loader import load_schema_config


class IngestionSchemaTests(unittest.TestCase):
    def test_yaml_maps_types_and_primary_keys(self) -> None:
        config = load_schema_config(
            Path(__file__).parents[1] / "gestao_manutencao_industrial_schema.yaml"
        )
        schemas = {
            table_name: build_bq_schema(table_config["columns"])
            for table_name, table_config in config["tables"].items()
        }
        schema = schemas["equipamentos"]

        self.assertEqual(
            schema[0],
            bigquery.SchemaField("id", DTYPE_TO_BIGQUERY["int_seq"], mode="REQUIRED"),
        )
        self.assertEqual(
            schema[1],
            bigquery.SchemaField(
                "tag_ativo", DTYPE_TO_BIGQUERY["str"], mode="REQUIRED"
            ),
        )
        self.assertEqual(
            schema[5],
            bigquery.SchemaField(
                "data_instalacao", DTYPE_TO_BIGQUERY["date"], mode="REQUIRED"
            ),
        )
        self.assertEqual(
            schemas["tecnicos"][1],
            bigquery.SchemaField(
                "nome_completo", DTYPE_TO_BIGQUERY["name"], mode="REQUIRED"
            ),
        )
        self.assertEqual(
            schemas["ordens_servico"][1],
            bigquery.SchemaField(
                "equipamento_id", DTYPE_TO_BIGQUERY["int"], mode="REQUIRED"
            ),
        )
        self.assertEqual(
            schemas["ordens_servico"][6],
            bigquery.SchemaField(
                "data_conclusao", DTYPE_TO_BIGQUERY["date"], mode="NULLABLE"
            ),
        )
        self.assertEqual(
            schemas["ordens_servico"][10],
            bigquery.SchemaField(
                "descricao_servico", DTYPE_TO_BIGQUERY["text"], mode="NULLABLE"
            ),
        )

    def test_parser_accepts_json_array_and_json_lines(self) -> None:
        self.assertEqual(
            parse_json_records(b'[{"id":1},{"id":2}]'),
            [{"id": 1}, {"id": 2}],
        )
        self.assertEqual(
            parse_json_records(b'{"id":1}\n{"id":2}\n'),
            [{"id": 1}, {"id": 2}],
        )

    def test_parser_accepts_repository_equipamentos_file(self) -> None:
        sample_path = Path(__file__).parents[2] / "files" / "equipamentos.json"

        records = parse_json_records(sample_path.read_bytes())

        self.assertEqual(len(records), 50)
        self.assertEqual(records[0]["id"], 1)
        self.assertEqual(records[-1]["id"], 50)

    def test_parser_rejects_non_object_records(self) -> None:
        with self.assertRaises(ValueError):
            parse_json_records(b"[1, 2]")

    def test_validation_rejects_columns_missing_from_yaml(self) -> None:
        schema = [bigquery.SchemaField("id", "INT64")]
        with self.assertRaisesRegex(ValueError, "Colunas não definidas"):
            validate_records([{"unexpected": 1}], schema)


class IngestionExecutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.schema_path = (
            Path(__file__).parents[1] / "gestao_manutencao_industrial_schema.yaml"
        )
        self.schemas = {
            "equipamentos": [bigquery.SchemaField("id", "INT64", mode="REQUIRED")]
        }
        self.blob = Mock()
        self.blob.name = "raw/gestao_manutencao_industrial/equipamentos/equip.json"
        self.blob.download_as_bytes.return_value = b'[{"id": 1}]'

    def configure_clients(self, storage_client_class, bigquery_client_class) -> None:
        storage_client = storage_client_class.return_value
        storage_client.bucket.return_value = Mock()
        storage_client.list_blobs.side_effect = (
            lambda bucket, prefix: [self.blob] if prefix.endswith("/equipamentos/") else []
        )
        bigquery_client = bigquery_client_class.return_value
        bigquery_client.project = "test-project"
        bigquery_client.insert_rows_json.return_value = []

    def test_load_appends_then_moves_and_logs_success(self) -> None:
        with (
            patch("ingestion.main.storage.Client") as storage_client_class,
            patch("ingestion.main.bigquery.Client") as bigquery_client_class,
            patch(
                "ingestion.main.ensure_bigquery_objects",
                return_value=self.schemas,
            ),
        ):
            self.configure_clients(storage_client_class, bigquery_client_class)
            bigquery_client = bigquery_client_class.return_value
            bigquery_client.load_table_from_file.return_value.result.return_value = None

            processed = ingest_files("test-bucket", self.schema_path)

        self.assertEqual(processed, 1)
        job_config = bigquery_client.load_table_from_file.call_args.kwargs["job_config"]
        self.assertEqual(job_config.write_disposition, bigquery.WriteDisposition.WRITE_APPEND)
        storage_client_class.return_value.bucket.return_value.copy_blob.assert_called_once_with(
            self.blob,
            storage_client_class.return_value.bucket.return_value,
            "processed/gestao_manutencao_industrial/equipamentos/equip.json",
        )
        self.blob.delete.assert_called_once()
        log_row = bigquery_client.insert_rows_json.call_args.args[1][0]
        self.assertEqual(log_row["status"], "SUCCESS")
        self.assertEqual(log_row["rows_processed"], 1)

    def test_load_failure_does_not_move_file_and_logs_error(self) -> None:
        with (
            patch("ingestion.main.storage.Client") as storage_client_class,
            patch("ingestion.main.bigquery.Client") as bigquery_client_class,
            patch(
                "ingestion.main.ensure_bigquery_objects",
                return_value=self.schemas,
            ),
        ):
            self.configure_clients(storage_client_class, bigquery_client_class)
            bigquery_client = bigquery_client_class.return_value
            bigquery_client.load_table_from_file.return_value.result.side_effect = (
                RuntimeError("BigQuery indisponível")
            )

            with self.assertRaisesRegex(RuntimeError, "falharam"):
                ingest_files("test-bucket", self.schema_path)

        self.blob.delete.assert_not_called()
        log_row = bigquery_client.insert_rows_json.call_args.args[1][0]
        self.assertEqual(log_row["status"], "ERROR")
        self.assertIn("BigQuery indisponível", log_row["error_message"])


if __name__ == "__main__":
    unittest.main()
