from pathlib import Path
from typing import Any

import yaml


def load_schema_config(schema_path: Path) -> dict[str, Any]:
    with schema_path.open(encoding="utf-8") as schema_file:
        config = yaml.safe_load(schema_file)

    if not isinstance(config, dict) or not config.get("domain"):
        raise ValueError("O YAML precisa definir um domínio.")
    if not isinstance(config.get("tables"), dict) or not config["tables"]:
        raise ValueError("O YAML precisa definir ao menos uma tabela.")
    return config
