select
    equipamento_id,
    count(*) as total_os,
    countif(tipo_manutencao = 'Corretiva') as total_os_corretivas,
    sum(horas_parada) as horas_parada_total,
    avg(if(status = 'Finalizada', horas_parada, null)) as mttr,
    safe_divide(
        countif(tipo_manutencao = 'Corretiva'),
        count(*)
    ) as taxa_recorrencia
from {{ ref('int_ordens_servico_enriched') }}
group by equipamento_id
