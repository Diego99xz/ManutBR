select
    setor,
    ano_mes,
    tipo_manutencao
from {{ ref('fct_facilities_custos') }}
group by
    setor,
    ano_mes,
    tipo_manutencao
having count(*) > 1
