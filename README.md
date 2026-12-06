# 🌦️ ClimaTech Goiás — Painel Climático e Pipeline ETL (2000–2026)

> 🚧 **Status do Projeto: Em desenvolvimento ativo**  
> A base histórica (2000–2026) para os **246 municípios de Goiás** está sendo coletada e validada de forma incremental devido aos limites diários da API gratuita da Open-Meteo. Os anos já consolidados alimentam o painel ao vivo automaticamente.

🔗 **Acesse o Painel Online:** [climatech-go.streamlit.app](https://climatech-go.streamlit.app)

---

## 🎯 Objetivo
Construir um ecossistema completo de dados meteorológicos para todos os **246 municípios do Estado de Goiás**, reunindo:
- **Série histórica homogênea (2000–2026)** via reanálise **ERA5-Seamless (Open-Meteo)**, evitando falhas e lacunas de estações físicas.
- **Previsão operacional de 7 dias** em tempo real.
- **Painel interativo em Streamlit** otimizado para desktop e celular.

---

## 📁 Estrutura Atual do Projeto

```text
clima_tech/
├── .streamlit/
│   └── config.toml                # Configuração de tema escuro padrão
├── app/
│   └── iniciar.py                 # Painel interativo Streamlit + Plotly
├── dados/
│   ├── municipios_goias.csv       # Base IBGE dos 246 municípios com lat/lon
│   └── historico/                 # Arquivos anuais comprimidos (.csv.gz)
├── scripts/
│   ├── 01_baixar_municipios.py    # Extração e filtro dos 246 municípios (UF 52)
│   └── 02_baixar_historico.py     # Coletor incremental/retomável em Python puro
└── requirements.txt               # Dependências do ambiente
```

---

## 🗺️ Roadmap (Etapas do Projeto)

- [x] Mapeamento geográfico dos **246 municípios de Goiás** (IBGE)
- [x] Coletor histórico incremental e resiliente a *rate limit* (`02_baixar_historico.py`)
- [x] Painel interativo em **Streamlit + Plotly** publicado no **Streamlit Cloud**
- [x] Previsão de 7 dias integrada por município
- [ ] Consolidação completa da série histórica **2000–2026** *(em andamento)*
- [ ] Automação da previsão a cada 6 horas via **GitHub Actions (`.yml`)**
- [ ] Módulo de **Machine Learning** para análise de tendências e modelagem climática

---

## 🛠️ Tecnologias Utilizadas
- **Linguagem:** Python 3
- **Coleta e Tratamento:** `requests`, `csv`, `gzip`, `pandas`
- **Visualização e Deploy:** `streamlit`, `plotly`, Streamlit Cloud
- **Fonte de Dados:** [Open-Meteo API](https://open-meteo.com/) (ERA5-Seamless & Forecast)