# Dados Públicos SGB/CPRM — Pesquisa Goiás (Ouro)

Pacote de dados geoscientificos públicos (SGB/CPRM) coletados localmente por Rafael (`DevFarias11`) e disponibilizados para o time (**Cauã** e **Gabryel**) avaliarem integração com o pipeline `mapda/` e expansão além de Crixás/GO.

> Todos os arquivos abaixo são de fontes públicas (SGB/CPRM), possuem coordenadas geográficas (`latitude`/`longitude`) e têm tamanho individual abaixo do limite de 25 MB do CI Gate (`.github/workflows/ci.yml`).

---

## 1. Geoquímica Bruta de Goiás (`raw/`) — 2.276 amostras

| Arquivo | Amostras | Colunas | Descrição |
| :--- | :---: | :---: | :--- |
| `sgb_goias_metalogenia_solo_sed_au.csv` | 1.735 | 33 | Solo e sedimento multielementar para ouro (Metalogenia Goiás) |
| `sgb_goias_bambui_pontalina_bateia_au.csv` | 282 | 34 | Concentrado de bateia na região de Bambuí / Pontalina (GO) |
| `sgb_goias_folha_ipora_oeste_solo_au.csv` | 112 | 34 | Amostras de solo na Folha Iporá Oeste (GO) |
| `sgb_goias_ambiental_sedimento_multielem_au.csv` | 99 | 34 | Sedimento multielementar (levantamento ambiental GO) |
| `sgb_noroeste_goias_sedimento_au.csv` | 48 | 26 | Sedimento de corrente no Noroeste de Goiás |

---

## 2. Mapas e Referências Geológicas (`reference_maps/`)

| Arquivo | Tamanho aprox. | Descrição |
| :--- | :---: | :--- |
| `sgb_ocorrencias_minerais_go_mt_mg_pa.csv` | 1,7 MB | 13.235 ocorrências minerais catalogadas (GO, MT, MG, PA) |
| `sgb_litologia_estados_regioes.json` | 4,2 MB | Polígonos de unidades litológicas (SGB) |
| `sgb_estruturas_falhas_regioes.json` | 1,6 MB | Estruturas e falhas geológicas regionais |
| `sgb_distritos_auriferos_br.geojson` | 3,2 MB | Distritos auríferos do Brasil |
| `sgb_provincias_auriferas_br.geojson` | 871 KB | Províncias auríferas do Brasil |
| `folha_ipora_se22vb_referencia.json` | 1,9 KB | Metadados de referência da Folha Iporá (SE-22-V-B) |
