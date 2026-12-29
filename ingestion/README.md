# Ingestão no BigQuery

O Cloud Run Job lê arquivos `.json`, `.jsonl` e `.ndjson` do Cloud Storage e
carrega cada arquivo na tabela BigQuery correspondente ao diretório:

```text
gs://<GCS_BUCKET>/<RAW_PREFIX>/<domain>/<table>/
```

O padrão é `raw/gestao_manutencao_industrial/<table>/`. O conteúdo deve ser um
objeto JSON, uma lista de objetos, um envelope com `records` ou `data`, ou JSONL.
Os nomes das colunas precisam corresponder às colunas definidas no YAML.
O código separa a leitura da configuração em `schema_loader.py`, a montagem dos
schemas BigQuery em `bg_schemas.py` e a execução da ingestão em `main.py`.
Chaves primárias e estrangeiras são obrigatórias; as demais colunas são
obrigatórias por padrão e ficam opcionais quando o YAML define `nullable`.

O dataset usa o `domain` do YAML, a menos que `BQ_DATASET` seja informado. O
dataset, as tabelas definidas no YAML e a tabela `ingestion_logs` são criados se
ainda não existirem. A carga usa `WRITE_APPEND`. Após a carga, o arquivo é
movido para `processed/<domain>/<table>/` no mesmo bucket. Cada arquivo gera
uma linha de sucesso ou erro em `ingestion_logs`.

## Configuração

Variáveis de ambiente:

| Variável | Obrigatória | Padrão |
| --- | --- | --- |
| `GCS_BUCKET` | Sim | — |
| `BQ_DATASET` | Não | `domain` definido no YAML |
| `RAW_PREFIX` | Não | `raw` |
| `PROCESSED_PREFIX` | Não | `processed` |
| `SCHEMA_PATH` | Não | YAML incluído em `ingestion/` |
| `LOG_LEVEL` | Não | `INFO` |

O Cloud Run Job deve usar uma service account com permissão para listar, ler,
copiar e excluir objetos no bucket, criar datasets/tabelas e executar jobs e
inserções no BigQuery. A autenticação usa Application Default Credentials; não
inclua chaves de service account na imagem.

## Build e execução

Na raiz do projeto, construa e publique a imagem:

```powershell
gcloud builds submit --tag gcr.io/SEU_PROJETO/manutbr-ingestion ingestion
```

Crie o Job (ajuste projeto, região e bucket):

```powershell
gcloud run jobs create manutbr-ingestion `
  --image gcr.io/SEU_PROJETO/manutbr-ingestion `
  --region us-central1 `
  --service-account SUA_SERVICE_ACCOUNT `
  --set-env-vars GCS_BUCKET=SEU_BUCKET
```

Execute sob demanda com:

```powershell
gcloud run jobs execute manutbr-ingestion --region us-central1
```

O Job retorna erro se algum arquivo falhar, após tentar processar e registrar
todos os arquivos encontrados. Um agendamento periódico pode ser configurado
com Cloud Scheduler chamando a API de execução do Cloud Run Job.
