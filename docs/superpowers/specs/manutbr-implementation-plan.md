# Plano de Implementação — ManutBR dbt Transformations

**Referência:** [PRD ManutBR](./manutbr-prd.md)

**Stack:** dbt Core + BigQuery

## Contexto

O projeto dbt existe em `ManutBR/` com estrutura padrão, mas apenas modelos de exemplo. A camada Staging já está disponível no BigQuery, gerada pelo Cloud Run. O trabalho consiste em construir as camadas Intermediate e Marts.

### Ambiente GCP

| Recurso | Configuração |
|---|---|
| Projeto GCP | `manutbr-519122` |
| Bucket GCS | `manut-landing-dev` |
| Cloud Run | `ingestion-manutbr` |
| Região Cloud Run | `us-central1` |
| Localização BigQuery | `US` |
| Dataset Staging | `staging` |
| Dataset Intermediate planejado | `intermediate` |
| Dataset Marts planejado | `marts` |
| Domínio | `gestao_manutencao_industrial` |
| Projeto dbt | `ManutBR` |

---

## Fase 1 — Configurar o projeto dbt

### Tarefa 1.1 — Atualizar `dbt_project.yml`

Substituir futuramente a configuração de exemplo pelas camadas reais com materialização e schemas definidos pelo professor:

```yaml
models:
  ManutBR:
    intermediate:
      +materialized: ephemeral
      +schema: intermediate
    marts:
      +materialized: table
      +schema: marts
```

Staging não é gerenciada pelo dbt. É produzida pelo Cloud Run diretamente no dataset `staging`.

### Tarefa 1.2 — Remover modelos de exemplo

Planejar a exclusão completa do diretório `models/example/`.

Não realizar a exclusão nesta etapa.

### Tarefa 1.3 — Criar definição de sources

Arquivo planejado:

`models/intermediate/_gestao_manutencao__sources.yml`

```yaml
version: 2

sources:
  - name: gestao_manutencao_industrial
    database: manutbr-519122
    schema: staging
    tables:
      - name: equipamentos
        columns:
          - name: id
            tests: [unique, not_null]

      - name: tecnicos
        columns:
          - name: id
            tests: [unique, not_null]

      - name: ordens_servico
        columns:
          - name: id
            tests: [unique, not_null]

          - name: equipamento_id
            tests:
              - not_null
              - relationships:
                  to: source('gestao_manutencao_industrial', 'equipamentos')
                  field: id

          - name: tecnico_id
            tests:
              - not_null
              - relationships:
                  to: source('gestao_manutencao_industrial', 'tecnicos')
                  field: id
```

---

## Fase 2 — Modelos Intermediate

### Tarefa 2.1 — `int_ordens_servico_enriched`

**Arquivo:** `models/intermediate/int_ordens_servico_enriched.sql`

Join entre `ordens_servico`, `equipamentos` e `tecnicos`.

Resultado: uma linha por OS com todos os atributos desnormalizados necessários para os marts.

Colunas relevantes:

- Da OS: todas as colunas originais.
- Do equipamento: `nome_equipamento`, `setor`, `criticidade`, `tag_ativo`.
- Do técnico: `nome_completo`, `especialidade`, `nivel_experiencia`.

Materialização: `ephemeral` (sem tabela física, compilado inline nos marts).

### Tarefa 2.2 — `int_equipamentos_parada`

**Arquivo:** `models/intermediate/int_equipamentos_parada.sql`

Agregar por `equipamento_id` a partir de `int_ordens_servico_enriched`:

- `total_os` — total de OS por equipamento.
- `total_os_corretivas` — OS com `tipo_manutencao = 'Corretiva'`.
- `horas_parada_total` — soma de `horas_parada`.
- `mttr` — média de `horas_parada`, considerando apenas OS finalizadas.
- `taxa_recorrencia` — `total_os_corretivas / total_os`.

Filtrar apenas OS com `status = 'Finalizada'` para métricas de MTTR.

Materialização: `ephemeral`.

### Tarefa 2.3 — Documentação dos modelos Intermediate

Planejar a criação de `models/intermediate/_intermediate__models.yml` com `description` para cada modelo e coluna calculada.

---

## Fase 3 — Modelos Marts

### Tarefa 3.1 — `fct_facilities_custos`

**Arquivo:** `models/marts/fct_facilities_custos.sql`

Agregar custos por `setor`, `data_abertura` truncada por mês e tipo de manutenção, a partir de `int_ordens_servico_enriched`.

Colunas:

- `setor`
- `ano_mes` — `DATE_TRUNC(data_abertura, MONTH)`
- `tipo_manutencao`
- `total_os`
- `custo_pecas_total`
- `custo_mao_obra_total`
- `custo_total` — soma dos dois custos.
- `custo_medio_por_os`

Materialização: `table`.

### Tarefa 3.2 — `fct_equipamentos_parada`

**Arquivo:** `models/marts/fct_equipamentos_parada.sql`

Consumir `int_equipamentos_parada` e atributos do equipamento de `int_ordens_servico_enriched`.

Colunas:

- `equipamento_id`
- `tag_ativo`
- `nome_equipamento`
- `setor`
- `criticidade`
- `total_os`
- `total_os_corretivas`
- `horas_parada_total`
- `mttr`
- `taxa_recorrencia`

Ordenar por `horas_parada_total DESC` para facilitar o consumo analítico.

Materialização: `table`.

### Tarefa 3.3 — `fct_tecnicos_performance`

**Arquivo:** `models/marts/fct_tecnicos_performance.sql`

Agregar por `tecnico_id` a partir de `int_ordens_servico_enriched`.

Colunas:

- `tecnico_id`
- `nome_completo`
- `especialidade`
- `nivel_experiencia`
- `total_os_concluidas` — OS com `status = 'Finalizada'`.
- `custo_mao_obra_total`
- `custo_mao_obra_medio`
- `tempo_medio_atendimento` — média de `horas_parada`.

Materialização: `table`.

### Tarefa 3.4 — Documentação e testes dos Marts

Planejar a criação de `models/marts/_marts__models.yml` com:

- `description` para cada modelo e coluna.
- Testes `unique` e `not_null` nas chaves primárias.
- Teste `accepted_values` em `criticidade` (`A`, `B`, `C`).
- Teste `accepted_values` em `tipo_manutencao` (`Preventiva`, `Corretiva`, `Preditiva`).

---

## Fase 4 — Validação final

### Tarefa 4.1 — Executar `dbt build`

Comando planejado:

```text
dbt build
```

Validar todos os modelos e testes em sequência.

Reportar eventuais falhas antes de realizar correções.

### Tarefa 4.2 — Gerar e verificar lineage

Comandos planejados:

```text
dbt docs generate
dbt docs serve
```

Confirmar que o DAG apresenta o fluxo `source → int → fct`, sem dependências quebradas.

### Tarefa 4.3 — Validar KPIs no BigQuery

Planejar queries diretamente nos marts do projeto `manutbr-519122` para confirmar os indicadores definidos pelo professor:

- MTTR por equipamento.
- Custo total por setor/mês.
- OS concluídas por técnico.

---

## Ordem de execução

```text
1.1 → 1.2 → 1.3
      ↓
2.1 → 2.2 → 2.3
      ↓
3.1 → 3.2 → 3.3 → 3.4
      ↓
4.1 → 4.2 → 4.3
```

---

## Referências

- [PRD ManutBR](./manutbr-prd.md)
- [Schema das fontes](../../../files/gestao_manutencao_industrial_schema.yaml)
- Plano de implementação original do professor.
- Skill `dbt-transformation-patterns`, utilizada pelo professor no Claude Code para elaborar o plano original.

## Observações técnicas

As observações abaixo são registradas separadamente e não alteram as regras ou tarefas originais:

- O PRD utiliza o prefixo `mart_`, enquanto o plano do professor utiliza `fct_`. Preserve os nomes de cada documento.
- Verificar futuramente se a configuração padrão de schemas do dbt produzirá exatamente o dataset `marts`, sem prefixos adicionais.
- Os modelos Intermediate são `ephemeral` e não geram tabelas físicas próprias.
- O PRD descreve recorrência como quantidade de OS corretivas, enquanto o plano utiliza a proporção entre OS corretivas e total de OS.
- O plano restringe o MTTR às OS finalizadas.
- A granularidade de `fct_facilities_custos` combina setor, mês e tipo de manutenção e deverá ser considerada nos testes de unicidade.
- A cobertura de todos os KPIs do PRD ainda deverá ser validada.
- O Cloud Scheduler está previsto no PRD, mas não possui tarefa específica neste plano de transformações dbt.
- A possível divergência `dbt-cor==1.11.8` no `requirements.txt` permanece pendente.
- A conexão final do dbt com BigQuery e as validações operacionais pendentes devem ser confirmadas antes da implementação.

## Verificação de aderência ao estado atual

- O `dbt_project.yml` atual ainda contém a configuração de exemplo para `models/example/`; nenhuma alteração foi feita nessa configuração.
- O schema declarativo de fontes contém as tabelas `equipamentos`, `tecnicos` e `ordens_servico`, as chaves `id`, as referências de equipamento e técnico e os campos de negócio usados no plano.
- O arquivo `requirements.txt` declara `dbt-cor==1.11.8` e `dbt-bigquery==1.11.1`; a possível divergência indicada acima permanece sem correção.
- A comparação com o PRD identificou as diferenças de prefixo e escopo registradas nas observações técnicas. Nenhuma dessas diferenças foi resolvida ou reinterpretada neste documento.

