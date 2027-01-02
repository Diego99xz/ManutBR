# ManutBR — Produto de Dados de Gestão de Manutenção Industrial

**Versão:** 1.0  
**Status:** Em desenvolvimento

## 1. Visão do Produto

ManutBR é um produto de dados end-to-end para gestão de manutenção industrial, construído sobre GCP. Ele conecta dados operacionais brutos (ordens de serviço, equipamentos, técnicos) a KPIs estratégicos de facilities e disponibilidade de ativos, permitindo que gestores tomem decisões baseadas em dados sobre paradas, custos e desempenho da equipe técnica.

### Problema que resolve

Dados de manutenção ficam fragmentados em sistemas operacionais sem visibilidade analítica. Gestores não sabem quais equipamentos param mais, qual o custo real por ativo, nem a performance dos técnicos.

### Público-alvo

| Perfil | Necessidade |
|---|---|
| Gestores de facilities | KPIs de custo e disponibilidade por setor |
| Coordenadores de manutenção | Performance de técnicos e recorrência de falhas |
| Engenheiros de dados | Pipeline confiável, testado e documentado |
| Analistas de BI | Camada Marts pronta para consumo em qualquer ferramenta |

### Fora de escopo

- Desenvolvimento de dashboards ou relatórios visuais.
- Integração com sistemas CMMS externos.
- Notificações ou alertas operacionais em tempo real.

## 2. KPIs & Métricas de Negócio

As definições abaixo são as estabelecidas pelo professor.

### Facilities

| KPI | Descrição |
|---|---|
| Custo total de manutenção por setor | Soma de `custo_pecas + custo_mao_obra` agrupado por setor, mensal e anual |
| Custo médio por OS por setor | Média de custo total por ordem de serviço por setor |
| Distribuição por tipo de manutenção | Percentual de OS Preventiva / Corretiva / Preditiva |
| OS abertas vs. concluídas | Volume de ordens por status no período |

### Parada de Equipamentos

| KPI | Descrição |
|---|---|
| MTTR (Mean Time to Repair) | Média de `horas_parada` por equipamento |
| Horas totais de parada | Soma de `horas_parada` por equipamento e setor |
| Taxa de recorrência de falhas | Número de OS corretivas por equipamento no período |
| Equipamentos críticos com maior parada | Equipamentos com criticidade A e maior MTTR |

### Performance de Técnicos

| KPI | Descrição |
|---|---|
| OS concluídas por técnico | Contagem de OS com status `Finalizada` por técnico no período |
| Custo médio de mão de obra por especialidade | Média de `custo_mao_obra` por especialidade |
| Tempo médio de atendimento por nível | Média de `horas_parada` agrupado por `nivel_experiencia` |

## 3. Arquitetura de Dados

### Stack

- Armazenamento de arquivos: Google Cloud Storage (GCS).
- Ingestão: Cloud Run (Python / Flask).
- Data Warehouse: BigQuery.
- Transformações: dbt Core.
- Orquestração: Cloud Scheduler (Fase 3).

### Camadas

| Camada | Responsável | Dataset BQ | Responsabilidade |
|---|---|---|---|
| Staging | Cloud Run | `staging` | Ingestão GCS → BQ, com tipagem conforme a implementação existente |
| Intermediate | dbt | `intermediate` | Joins, enriquecimento e regras de negócio entre entidades |
| Marts | dbt | `marts` | Modelos analíticos agregados, prontos para consumo de BI |

### Fluxo de dados

GCS (`raw/`) → Cloud Run → Staging (BQ) → dbt Intermediate → dbt Marts → BI (externo)

### Tabelas fonte (Staging)

| Tabela | Descrição |
|---|---|
| `equipamentos` | Cadastro de ativos industriais com criticidade e setor |
| `tecnicos` | Cadastro de técnicos com especialidade e nível |
| `ordens_servico` | Registro de OS com tipo, prioridade, custos e horas de parada |

`tipo_manutencao` é uma tabela de apoio sem arquivo de origem identificado. `ingestion_logs` é uma tabela de auditoria.

### Modelos dbt planejados

**Intermediate**

| Modelo | Descrição |
|---|---|
| `int_ordens_servico_enriched` | OS com dados desnormalizados de equipamento e técnico |
| `int_equipamentos_parada` | Cálculo de MTTR e horas paradas consolidadas por ativo |

**Marts**

| Modelo | Descrição |
|---|---|
| `mart_facilities_custos` | Custos de manutenção por setor e período |
| `mart_equipamentos_parada` | KPIs de disponibilidade, MTTR e recorrência de falhas |
| `mart_tecnicos_performance` | Produtividade e custo por técnico e especialidade |

### Nosso ambiente GCP

| Recurso | Configuração |
|---|---|
| Projeto GCP | `manutbr-519122` |
| Bucket GCS | `manut-landing-dev` |
| Localização do bucket | `US` |
| Serviço Cloud Run | `ingestion-manutbr` |
| Região do Cloud Run | `us-central1` |
| Dataset Staging | `staging` |
| Dataset Intermediate planejado | `intermediate` |
| Dataset Marts planejado | `marts` |
| Localização do BigQuery | `US` |
| Prefixo de entrada | `raw/` |
| Prefixo de arquivos processados | `processed/` |
| Domínio | `gestao_manutencao_industrial` |

### Observações técnicas

As observações desta subseção registram limitações dos dados, estado operacional e detalhes da implementação. Elas não alteram nem substituem as definições de negócio da Seção 2.

- O Cloud Run está implantado e as permissões IAM estão configuradas.
- A leitura dos arquivos JSON foi validada, assim como o carregamento no BigQuery em execuções anteriores.
- A volumetria de referência é de 50 equipamentos, 20 técnicos e 5.000 ordens de serviço, totalizando 5.070 registros.
- A cópia dos arquivos para `processed/` foi validada anteriormente.
- A permissão de exclusão foi concedida com condição IAM restrita ao prefixo `raw/`.
- A última execução do serviço Cloud Run retornou `{"status":"ok"}`. A validação final da volumetria, auditoria e movimentação dos arquivos ainda está pendente.
- O projeto dbt foi inicializado e as credenciais ADC foram configuradas. A conexão final do dbt com BigQuery ainda está pendente de confirmação.
- `tipo_manutencao` é definida pela implementação como tabela de apoio, mas não foi identificado arquivo de origem correspondente. `ingestion_logs` registra auditoria da ingestão e não é uma entidade de negócio.
- A implementação de ingestão usa schemas definidos em Python; há também um schema declarativo YAML, mas o ponto de entrada usa os schemas Python.
- O projeto dbt contém atualmente modelos de exemplo, sem os sources ou modelos do produto. Os testes presentes no schema de exemplo não cobrem as chaves das tabelas de negócio.
- A dependência declarada na raiz é `dbt-cor==1.11.8`, possível divergência em relação ao dbt Core esperado. A divergência permanece registrada, sem correção nesta etapa.
- Os campos de data documentados são do tipo `DATE`, sem precisão de horário. `horas_parada` representa horas de parada, não necessariamente a duração do reparo ou o tempo efetivo de atendimento; portanto, as definições de MTTR e tempo médio de atendimento devem ser mantidas conforme a Seção 2, sem presumir que os dados comprovem duração efetiva.
- Os dados de exemplo apresentam combinações inconsistentes entre status e data de conclusão. Não há histórico de mudanças de status. O tratamento de ordens canceladas ou em andamento e a atribuição de período não estão detalhados nos dados, não cabendo a este documento estabelecer regras adicionais.
- Não há identificador ou classificação de falha documentado além do tipo de manutenção; a recorrência deve seguir a definição do KPI na Seção 2, sem inferir outra regra.
- Não há calendário de operação ou horas planejadas documentadas para validar disponibilidade. Esta limitação técnica não altera os KPIs definidos pelo professor.

## 4. Roadmap por Fases

### Fase 1 — Fundação

- Pipeline de ingestão GCS → BQ (Cloud Run).
- Camada Staging com tabelas: `equipamentos`, `tecnicos`, `ordens_servico`.
- Audit log de ingestão (`ingestion_logs`) no BigQuery.

A implementação existe, mas as validações finais da última execução ainda estão pendentes, conforme registrado em “Observações técnicas”.

### Fase 2 — Transformações dbt

- Configuração do projeto dbt conectado ao BigQuery.
- Modelos Intermediate: `int_ordens_servico_enriched`, `int_equipamentos_parada`.
- Testes de qualidade: `not_null`, `unique`, `relationships` nas chaves primárias e estrangeiras.

### Fase 3 — Marts & Entrega ao Negócio

- `mart_facilities_custos`.
- `mart_equipamentos_parada` (MTTR, horas paradas, recorrência).
- `mart_tecnicos_performance`.
- Documentação dbt (descriptions e lineage para todos os modelos).
- Agendamento da ingestão via Cloud Scheduler.

## 5. Critérios de Sucesso

- Camada Marts disponível no BigQuery com dados atualizados diariamente.
- Todos os KPIs definidos na Seção 2 calculáveis a partir dos marts.
- Cobertura de testes dbt em todas as chaves primárias e estrangeiras.
- Lineage documentado do raw ao mart para todos os modelos.

As validações operacionais específicas do ambiente GCP e suas pendências estão registradas separadamente em “Observações técnicas”.
