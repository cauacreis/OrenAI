# Comparativo OrenAI × MINML

> **Fonte e limite:** os dados da MINML vêm de pesquisa web (site minml.co.uk, comunicados públicos de Talon Resources e Mila Resources via LSE/RNS). Não temos acesso ao modelo, aos dados nem a métricas auditadas deles. Os números da OrenAI vêm de [`GUIA_CRIXAS_E_PROXIMOS_PASSOS.md`](GUIA_CRIXAS_E_PROXIMOS_PASSOS.md).

## 1. Quem é a MINML
Empresa de Londres (fundadores de Cambridge), com plataforma de IA para priorização de alvos (**PRISM**). Entrega mapas de prospectividade, ranking de alvos e incerteza, ligados à geologia que os justifica.

## 2. Provas públicas da MINML

| Caso | O que foi reportado |
| :--- | :--- |
| **Talon Resources, Eagle Lake (Ontário)** | Teste cego na propriedade: 9 de 10 ocorrências de ouro conhecidas ficaram no quartil superior. O PRISM apontou 13 alvos e colocou **Cedar Trench no percentil 99,9**. O furo EG-26-07 nesse alvo deu **21,25 m @ 2,19 g/t Au** (incluindo 8,75 m @ 5,05 g/t) e, depois, 126,8 m @ 0,81 g/t. |
| **Mila Resources, Yarrol (Queensland)** | Alvos ranqueados por ML ao longo de um corredor de falha de 20 km (só 1 km tinha sido testado). Programa de 9 furos / 1.400 m. A mineralização passou de ~70 m para ~170 m de profundidade. Ex.: 43 m @ 1,06 g/t Au e 2 m @ 11,85 g/t Au. Nesse caso o comunicado mistura alvos de ML e alvos geológicos da própria Mila, então o mérito exclusivo do ML não está isolado. |

## 3. Comparação

| Eixo | MINML | OrenAI hoje | Lacuna |
| :--- | :--- | :--- | :--- |
| Validação cega | 9/10 ocorrências no quartil superior (Eagle Lake) | Crixás: Top 20 = 17/20 (85%, 6,09x), Top 50 = 38/50 (76%) | Equivalente em espírito. A nossa é reproduzível e pública. |
| **Validação por furo real** | Sim (Talon, Mila) | **Não** | **Principal** |
| Dados de entrada | Geofísica aérea, mapas, geoquímica, sensoriamento remoto, texto | Geoquímica, litologia, falhas | Falta geofísica e raster |
| Modelo | Deep learning | Ensemble de árvores + TreeSHAP | Mais simples, mais auditável |
| Incerteza por alvo | Sim | Não (TASK-G3) | Média |
| Integração com GIS do cliente | Sim | Não | Alta, custo baixo |
| Clientes | Empresas listadas em bolsa | Nenhum | Alta |

## 4. Conclusões
1. **Não existe base para dizer "melhor que a MINML".** O posicionamento defensável é: *modelo auditável, com validação cega reproduzível em Crixás, focado na geologia brasileira*.
2. O que nos separa é **prova por furo**, **geofísica** e **entrega em GIS**, não a qualidade do algoritmo.
3. A métrica deles (percentil e quartil das ocorrências conhecidas) é fácil de reproduzir: dá para calcular na OrenAI e apresentar no mesmo formato.

## 5. Ações geradas
- `TASK-R4` / `TASK-C4` (exportação GIS) e `TASK-G4` (métrica percentil/quartil), em [`SPRINT_TASKS_3_DEVS.md`](SPRINT_TASKS_3_DEVS.md).
- Prioridade comercial: piloto sob NDA com empresa de Crixás/Goiás para obter um furo guiado pelo modelo.
