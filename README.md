# 🌦️ ClimaTech Goiás

[[https://img.shields.io/badge/Streamlit-Ao%20Vivo-FF4B4B?logo=streamlit&logoColor=white]](https://climatech-go.streamlit.app)
[[https://img.shields.io/badge/GitHub%20Actions-1h%20%7C%206h-2088FF?logo=github-actions&logoColor=white]](.github/workflows/atualizar_clima.yml)
[https://img.shields.io/badge/Status-Em%20desenvolvimento%20%28Fase%20ML%29-yellow]

Pipeline completo de dados meteorológicos e painel interativo (otimizado para desktop e celular) cobrindo **todos os 246 municípios de Goiás**, com **Tempo Agora ao vivo**, série histórica diária de **2000 a 2026 (27 anos)** e atualização automática na nuvem.

🔗 **Acesse o painel ao vivo:** [climatech-go.streamlit.app](https://climatech-go.streamlit.app)

---

## ✨ Principais funcionalidades

- **Cobertura estadual completa:** 246 municípios goianos com código IBGE, latitude e longitude.
- **Tempo Agora ao vivo (com fallback horário):** exibe temperatura atual, sensação térmica, máxima/mínima do dia, umidade, vento, condição do tempo (código WMO) e chance de chuva — consultando a Open-Meteo ao vivo (cache de 10 min) e caindo automaticamente para `dados/clima_atual.csv` (atualizado de 1 em 1h pelo robô) caso ocorra erro `429`.
- **Série histórica de 27 anos (2000–2026):** dados diários compactados (`.csv.gz`) para carregamento rápido e preparo para Machine Learning.
- **Calibração híbrida de precipitação:** integração entre reanálise global (**Open-Meteo / ERA5-Seamless**) e precipitação observada por satélite + pluviômetros brasileiros (**CPTEC/INPE MERGE**).
- **Automação 100% na nuvem:** `dados/clima_atual.csv` atualizado a cada **1 hora** e pacote completo (Previsão 7 Dias + ERA5 + MERGE/INPE) atualizado a cada **6 horas** (**00h, 06h, 12h e 18h BRT**), sem depender de computador ligado.
- **Sem erro `429` no Streamlit Cloud:** tanto a Previsão 7 Dias quanto o fallback do Tempo Agora leem arquivos locais do repositório, evitando bloqueios por IP compartilhado.
- **Visualização responsiva (tema escuro):**
  - Card **Tempo Agora** no topo com máxima/mínima do dia;
  - 4 cards de KPIs anuais (Máxima Absoluta, Mínima Absoluta, Precipitação Acumulada comparativa e Maior Chuva Diária);
  - Gráficos interativos em Plotly (Temperaturas, Precipitação Diária e Vento);
  - Aba de Previsão 7 Dias com data/hora da última execução do robô;
  - Seletor mês a mês com 3 resumos rápidos e tabela diária formatada com 1 casa decimal.

---

## 🗄️ Fontes de dados e metodologia

| Dado | Fonte | Detalhes |
| :--- | :--- | :--- |
| **Municípios de Goiás (246)** | [municipios-brasileiros](https://github.com/kelvins/municipios-brasileiros) (IBGE) | Filtro `codigo_uf == 52` salvo em `dados/municipios_goias.csv` |
| **Temperatura, vento e radiação** | [Open-Meteo Historical API](https://open-meteo.com/en/docs/historical-weather-api) (`era5_seamless`) | Máxima, mínima, média, sensação térmica, vento máx. e radiação solar |
| **Tempo Agora & Previsão 7 dias** | [Open-Meteo Forecast API](https://open-meteo.com/en/docs) | Consulta ao vivo + cache horário em `dados/clima_atual.csv` e `dados/previsao_7dias.csv` |
| **Precipitação calibrada** | [CPTEC/INPE MERGE (GPM/DAILY)](https://ftp.cptec.inpe.br/modelos/tempo/MERGE/GPM/DAILY/) | Grade de ~10 km combinando satélite (IMERG/GPM) e pluviômetros de superfície (arquivos `.grib2`) |

### Por que combinar Open-Meteo + CPTEC/INPE (MERGE)?
Durante a validação em Goiás, identificamos duas limitações reais em dados meteorológicos gratuitos:
1. **Estações do INMET** apresentam falhas frequentes de transmissão (`NaN`), dificultando séries contínuas para Machine Learning.
2. **Modelos globais (ERA5 / ECMWF IFS)** suavizam pancadas convectivas isoladas (ex.: em Goiânia em 2025, `era5_seamless` registrou **800,2 mm** e `ecmwf_ifs` **786,7 mm**, enquanto o **MERGE/INPE** registrou **1.219,0 mm**).

Por outro lado, o diagnóstico nas 246 cidades (2026) mostrou que em **238 municípios (97%)** os dados do MERGE ficaram consistentes, mas em **8 cidades específicas** (como Alexânia e regiões serranas da Chapada dos Veadeiros) o pixel do MERGE apresentou subestimação severa por viés de sensor/relevo.

**Regra transparente adotada no painel (`app/iniciar.py`):**
- Para cada município e ano, o aplicativo compara o acumulado anual de **`INPE/MERGE`** (`precipitation_sum`) e **`Open-Meteo`** (`rain_sum`).
- A fonte com o **maior acumulado anual** é exibida como principal nos gráficos e tabelas, mantendo o total da **outra fonte visível logo abaixo** no card de Precipitação Acumulada para total transparência.

---

## ⚙️ Arquitetura de automação (100% na nuvem)

1. **`cron-job.org`** dispara uma requisição `POST` (`workflow_dispatch`) para a API do GitHub **de 1 em 1 hora**, evitando os atrasos comuns da fila `schedule` gratuita do GitHub Actions.
2. **GitHub Actions (`.github/workflows/atualizar_clima.yml`)** roda em Ubuntu Linux com `libeccodes`, `eccodes`, `cfgrib`, `xarray`, `numpy` e `requests`.
3. O script **`scripts/03_atualizar_clima_diario.py`**:
   - **Toda hora:** atualiza rapidamente `dados/clima_atual.csv` com o Tempo Agora das 246 cidades;
   - **Às 00h, 06h, 12h e 18h (BRT):** também atualiza `dados/previsao_7dias.csv`, preenche provisoriamente dias recentes ainda sem dado oficial (`past_days=7`), sobrescreve com dados oficiais do **ERA5-Seamless** assim que saem e prioriza a precipitação calibrada dos arquivos `.grib2` do **MERGE/INPE** (sem deixar o ERA5 sobrescrever uma chuva já calibrada).
4. O robô faz commit automático das alterações e o **Streamlit Cloud** atualiza o painel sozinho.

---

## 📁 Estrutura do projeto

```text
clima_tech/
├── .github/
│   └── workflows/
│       └── atualizar_clima.yml        # Robô do GitHub Actions (1h Tempo Agora / 6h completo)
├── .streamlit/
│   └── config.toml                    # Tema escuro padrão
├── app/
│   └── iniciar.py                     # Painel interativo Streamlit
├── dados/
│   ├── historico/
│   │   └── clima_goias_2000.csv.gz ... clima_goias_2026.csv.gz
│   ├── clima_atual.csv                # Tempo Agora das 246 cidades (atualizado de 1 em 1h)
│   ├── municipios_goias.csv           # 246 municípios de Goiás (IBGE)
│   └── previsao_7dias.csv             # Previsão 7 dias (atualizada de 6 em 6h)
├── scripts/
│   ├── 01_baixar_municipios.py        # Coleta e filtro dos 246 municípios (UF 52)
│   ├── 02_baixar_historico.py         # Coleta histórica 2000–2026 (Open-Meteo)
│   └── 03_atualizar_clima_diario.py   # Atualização automática (Tempo Agora + Open-Meteo + MERGE)
├── requirements.txt
└── README.md
```

---

## 💻 Como rodar localmente

```bash
git clone [https://github.com/celiovinicius-ds/Clima_Tech-GO.git](https://github.com/celiovinicius-ds/Clima_Tech-GO.git)
cd Clima_Tech-GO
python -m venv venv
# Windows (PowerShell): .\venv\Scripts\Activate.ps1
# Linux/Mac: source venv/bin/activate
pip install -r requirements.txt
streamlit run app/iniciar.py
```

> **Observação para Windows:** os scripts que leem `.grib2` (`xarray` + `cfgrib` + `eccodes`) foram executados em ambiente Linux (**Google Colab** para calibração histórica e **GitHub Actions** para atualização diária) para evitar incompatibilidades de DLL no Windows. O painel Streamlit consome apenas os arquivos `.csv` / `.csv.gz` já processados.

---

## 🗺️ Roadmap

- [x] Coleta dos 246 municípios de Goiás (IBGE)
- [x] Coleta histórica diária completa de 2000 a 2026 (Open-Meteo `era5_seamless`)
- [x] Painel interativo responsivo no Streamlit Cloud (tema escuro)
- [x] Automação na nuvem (GitHub Actions + `cron-job.org`)
- [x] Calibração da precipitação histórica e diária com **CPTEC/INPE (MERGE)**
- [x] Comparativo anual transparente **INPE/MERGE × Open-Meteo** no painel
- [x] Card **Tempo Agora** ao vivo com máxima/mínima do dia e fallback automático horário
- [ ] Módulo de **Machine Learning** sobre a série de 27 anos (previsão e detecção de anomalias)

---

## 👨‍💻 Autor

Desenvolvido por **Célio Vinícius** — estudante de Ciência de Dados.  
GitHub: [@celiovinicius-ds](https://github.com/celiovinicius-ds)