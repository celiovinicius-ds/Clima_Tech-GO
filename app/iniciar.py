import glob
import os
import requests
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="ClimaTech Goiás — Painel Climático",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    .stApp {
        background-color: #0e1117;
        color: #f8fafc;
    }
    .now-card {
        background: linear-gradient(135deg, #132238 0%, #161b22 100%);
        border: 1px solid #284264;
        border-radius: 12px;
        padding: 16px 20px;
        margin: 10px 0 18px 0;
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 14px;
    }
    .now-main {
        display: flex;
        align-items: baseline;
        gap: 12px;
    }
    .now-temp {
        font-size: 2.3rem;
        font-weight: 800;
        color: #f8fafc;
        line-height: 1;
    }
    .now-cond {
        font-size: 1.05rem;
        color: #93c5fd;
        font-weight: 600;
    }
    .now-meta {
        font-size: 0.88rem;
        color: #cbd5e1;
        line-height: 1.5;
    }
    .now-source {
        font-size: 0.74rem;
        color: #94a3b8;
        margin-top: 2px;
    }
    .kpi-card {
        background-color: #161b22;
        border: 1px solid #262c36;
        border-radius: 10px;
        padding: 16px 18px;
        margin-bottom: 12px;
    }
    .kpi-red    { border-left: 4px solid #ef4444; }
    .kpi-blue   { border-left: 4px solid #3b82f6; }
    .kpi-cyan   { border-left: 4px solid #06b6d4; }
    .kpi-purple { border-left: 4px solid #8b5cf6; }
    .kpi-label {
        font-size: 0.92rem;
        color: #cbd5e1;
        margin-bottom: 4px;
    }
    .kpi-value {
        font-size: 2rem;
        font-weight: 800;
        line-height: 1.15;
        margin-bottom: 4px;
    }
    .val-red    { color: #ef4444; }
    .val-blue   { color: #3b82f6; }
    .val-cyan   { color: #06b6d4; }
    .val-purple { color: #8b5cf6; }
    .kpi-sub {
        font-size: 0.80rem;
        color: #94a3b8;
    }
    .month-banner {
        background-color: #132a46;
        border: 1px solid #1e3a5f;
        border-radius: 8px;
        padding: 14px 16px;
        margin-bottom: 10px;
        font-size: 1.02rem;
        color: #60a5fa;
    }
    .month-banner strong {
        color: #93c5fd;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

MESES_PT = {
    1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
    5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
    9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro",
}

MAPA_WMO = {
    0: "☀️ Céu limpo",
    1: "🌤️ Poucas nuvens",
    2: "⛅ Parcialmente nublado",
    3: "☁️ Nublado",
    45: "🌫️ Neblina",
    48: "🌫️ Neblina intensa",
    51: "🌦️ Garoa leve",
    53: "🌦️ Garoa moderada",
    55: "🌧️ Garoa forte",
    61: "🌧️ Chuva leve",
    63: "🌧️ Chuva moderada",
    65: "🌧️ Chuva forte",
    80: "🌦️ Pancadas leves",
    81: "🌧️ Pancadas moderadas",
    82: "⛈️ Pancadas fortes",
    95: "⛈️ Trovoada",
    96: "⛈️ Trovoada com granizo",
    99: "⛈️ Temporal com granizo",
}


def descrever_wmo(codigo) -> str:
    try:
        return MAPA_WMO.get(int(codigo), "🌤️ Tempo variável")
    except (TypeError, ValueError):
        return "🌤️ Tempo variável"


@st.cache_data
def carregar_municipios():
    return pd.read_csv("dados/municipios_goias.csv")


def listar_anos_disponiveis():
    anos = set()
    for arq in glob.glob("dados/historico/clima_goias_*.csv.gz"):
        ano_str = os.path.basename(arq).replace("clima_goias_", "").replace(".csv.gz", "")
        if ano_str.isdigit():
            anos.add(int(ano_str))
    for arq in glob.glob("dados/historico/tmp/*_lote_*.csv.gz"):
        ano_str = os.path.basename(arq).split("_lote_")[0]
        if ano_str.isdigit():
            anos.add(int(ano_str))
    for arq in glob.glob("dados/historico/tmp/*_chunk_*.csv.gz"):
        ano_str = os.path.basename(arq).split("_chunk_")[0]
        if ano_str.isdigit():
            anos.add(int(ano_str))
    return sorted(anos, reverse=True)


@st.cache_data(ttl=300)
def carregar_ano(ano: int) -> pd.DataFrame:
    arq_completo = f"dados/historico/clima_goias_{ano}.csv.gz"
    if os.path.exists(arq_completo):
        df = pd.read_csv(arq_completo)
    else:
        lotes = sorted(
            glob.glob(f"dados/historico/tmp/{ano}_lote_*.csv.gz")
            + glob.glob(f"dados/historico/tmp/{ano}_chunk_*.csv.gz")
        )
        df = pd.concat([pd.read_csv(l) for l in lotes], ignore_index=True)

    if "time" in df.columns and "data" not in df.columns:
        df["data"] = pd.to_datetime(df["time"])
    else:
        df["data"] = pd.to_datetime(df["data"])

    if "municipio" in df.columns and "nome_municipio" not in df.columns:
        df["nome_municipio"] = df["municipio"]
    elif "nome" in df.columns and "nome_municipio" not in df.columns:
        df["nome_municipio"] = df["nome"]

    df["mes"] = df["data"].dt.month
    return df


@st.cache_data(ttl=300)
def carregar_clima_atual_local():
    caminho = "dados/clima_atual.csv"
    if not os.path.exists(caminho):
        return None
    return pd.read_csv(caminho)


@st.cache_data(ttl=300)
def carregar_previsao_local():
    caminho = "dados/previsao_7dias.csv"
    if not os.path.exists(caminho):
        return None
    return pd.read_csv(caminho)


@st.cache_data(ttl=600)
def buscar_clima_atual_ao_vivo(lat: float, lon: float):
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
        "hourly": "precipitation_probability",
        "forecast_hours": 1,
        "daily": "temperature_2m_max,temperature_2m_min",
        "forecast_days": 1,
        "timezone": "America/Sao_Paulo",
    }
    r = requests.get(url, params=params, timeout=10)
    r.raise_for_status()
    dados = r.json()
    cur = dados["current"]
    prob = dados.get("hourly", {}).get("precipitation_probability", [None])[0]
    daily = dados.get("daily", {})
    t_max = daily.get("temperature_2m_max", [None])[0]
    t_min = daily.get("temperature_2m_min", [None])[0]
    return {
        "temp": cur.get("temperature_2m"),
        "sensacao": cur.get("apparent_temperature"),
        "t_max": t_max,
        "t_min": t_min,
        "umidade": cur.get("relative_humidity_2m"),
        "chuva": cur.get("precipitation"),
        "prob": prob,
        "wmo": cur.get("weather_code"),
        "vento": cur.get("wind_speed_10m"),
        "origem": "ao vivo (Open-Meteo)",
    }


def obter_tempo_agora(info_cidade):
    try:
        return buscar_clima_atual_ao_vivo(float(info_cidade["latitude"]), float(info_cidade["longitude"]))
    except Exception:
        df_local = carregar_clima_atual_local()
        if df_local is None:
            return None
        linhas = df_local[df_local["codigo_ibge"] == info_cidade["codigo_ibge"]]
        if linhas.empty:
            return None
        row = linhas.iloc[0]

        t_max, t_min = None, None
        df_prev = carregar_previsao_local()
        if df_prev is not None:
            p_cid = df_prev[df_prev["codigo_ibge"] == info_cidade["codigo_ibge"]].sort_values("data")
            if not p_cid.empty:
                t_max = p_cid.iloc[0].get("temperature_2m_max")
                t_min = p_cid.iloc[0].get("temperature_2m_min")

        return {
            "temp": row.get("temperature_2m"),
            "sensacao": row.get("apparent_temperature"),
            "t_max": t_max,
            "t_min": t_min,
            "umidade": row.get("relative_humidity_2m"),
            "chuva": row.get("precipitation"),
            "prob": row.get("precipitation_probability"),
            "wmo": row.get("weather_code"),
            "vento": row.get("wind_speed_10m"),
            "origem": f"atualizado pelo robô em {row.get('atualizado_em', '')}",
        }


@st.cache_data(ttl=3600)
def buscar_previsao_7dias(lat: float, lon: float) -> pd.DataFrame:
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max",
        "forecast_days": 7,
        "timezone": "America/Sao_Paulo",
    }
    r = requests.get(url, params=params, timeout=20)
    r.raise_for_status()
    df_p = pd.DataFrame(r.json()["daily"])
    df_p["time"] = pd.to_datetime(df_p["time"]).dt.strftime("%d/%m/%Y")
    return df_p


municipios = carregar_municipios()
anos_disponiveis = listar_anos_disponiveis()

if not anos_disponiveis:
    st.warning("Nenhum dado encontrado em `dados/historico/`. Rode `python scripts/02_baixar_historico.py` primeiro.")
    st.stop()

st.sidebar.header("Filtros — Goiás (246 municípios)")
ano_sel = st.sidebar.selectbox("Ano", anos_disponiveis, index=0)

df_ano = carregar_ano(ano_sel)
cidades_no_ano = sorted(df_ano["nome_municipio"].unique())
idx_padrao = cidades_no_ano.index("Goiânia") if "Goiânia" in cidades_no_ano else 0
cidade_sel = st.sidebar.selectbox("Município", cidades_no_ano, index=idx_padrao)

if len(cidades_no_ano) < len(municipios):
    st.sidebar.info(f"Ano {ano_sel} em coleta ({len(cidades_no_ano)}/{len(municipios)} municípios disponíveis).")

info_cidade = municipios[municipios["nome"] == cidade_sel].iloc[0]
df_cid = df_ano[df_ano["codigo_ibge"] == info_cidade["codigo_ibge"]].sort_values("data").copy()

chuva_merge_ano = df_cid["precipitation_sum"].sum()
tem_om = "rain_sum" in df_cid.columns and df_cid["rain_sum"].notna().any()
chuva_om_ano = df_cid["rain_sum"].sum() if tem_om else None

if tem_om and chuva_om_ano > chuva_merge_ano:
    fonte_chuva = "Open-Meteo"
    df_cid["chuva_ativa"] = df_cid["rain_sum"].fillna(df_cid["precipitation_sum"])
    sub_chuva = f"Fonte: Open-Meteo<br>INPE/MERGE: {chuva_merge_ano:.1f} mm"
else:
    fonte_chuva = "INPE/MERGE"
    df_cid["chuva_ativa"] = df_cid["precipitation_sum"]
    if tem_om:
        sub_chuva = f"Fonte: INPE/MERGE<br>Open-Meteo: {chuva_om_ano:.1f} mm"
    else:
        sub_chuva = f"Total anual em {ano_sel}"

st.title(f"📊 Painel Climático: {cidade_sel} ({ano_sel})")
st.caption(
    "Monitoramento meteorológico consolidado: temperatura, vento e radiação via **ERA5-Seamless (Open-Meteo)** "
    "e precipitação usando a fonte de maior acumulado anual (**CPTEC/INPE MERGE** ou **Open-Meteo**)."
)

# Card Tempo Agora (ao vivo com fallback automático para o robô)
agora = obter_tempo_agora(info_cidade)
if agora and pd.notna(agora.get("temp")):
    prob_txt = f" · 🌧️ Chance chuva: <strong>{float(agora['prob']):.0f}%</strong>" if pd.notna(agora.get("prob")) else ""
    max_min_txt = ""
    if pd.notna(agora.get("t_max")) and pd.notna(agora.get("t_min")):
        max_min_txt = f" · ↑ <strong>{float(agora['t_max']):.1f} °C</strong> / ↓ <strong>{float(agora['t_min']):.1f} °C</strong>"
    st.markdown(
        f"""
        <div class="now-card">
          <div>
            <div class="now-main">
              <span class="now-temp">{float(agora['temp']):.1f} °C</span>
              <span class="now-cond">{descrever_wmo(agora.get('wmo'))}</span>
            </div>
            <div class="now-source">Tempo agora em {cidade_sel} · {agora['origem']}</div>
          </div>
          <div class="now-meta">
            🌡️ Sensação: <strong>{float(agora['sensacao']):.1f} °C</strong>{max_min_txt} ·
            💧 Umidade: <strong>{float(agora['umidade']):.0f}%</strong> ·
            💨 Vento: <strong>{float(agora['vento']):.1f} km/h</strong>{prob_txt}
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

row_max = df_cid.loc[df_cid["temperature_2m_max"].idxmax()]
row_min = df_cid.loc[df_cid["temperature_2m_min"].idxmin()]
chuva_total = df_cid["chuva_ativa"].sum()
row_chuva = df_cid.loc[df_cid["chuva_ativa"].idxmax()]

c1, c2, c3, c4 = st.columns(4)
with c1:
    st.markdown(
        f"""
        <div class="kpi-card kpi-red">
          <div class="kpi-label">🌡️ Temp. Máxima Absoluta</div>
          <div class="kpi-value val-red">{row_max['temperature_2m_max']:.1f} °C</div>
          <div class="kpi-sub">Registrada em: {row_max['data'].strftime('%d/%m/%Y')}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with c2:
    st.markdown(
        f"""
        <div class="kpi-card kpi-blue">
          <div class="kpi-label">❄️ Temp. Mínima Absoluta</div>
          <div class="kpi-value val-blue">{row_min['temperature_2m_min']:.1f} °C</div>
          <div class="kpi-sub">Registrada em: {row_min['data'].strftime('%d/%m/%Y')}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with c3:
    st.markdown(
        f"""
        <div class="kpi-card kpi-cyan">
          <div class="kpi-label">🌧️ Precipitação Acumulada</div>
          <div class="kpi-value val-cyan">{chuva_total:.1f} mm</div>
          <div class="kpi-sub">{sub_chuva}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with c4:
    st.markdown(
        f"""
        <div class="kpi-card kpi-purple">
          <div class="kpi-label">⛈️ Maior Chuva Diária</div>
          <div class="kpi-value val-purple">{row_chuva['chuva_ativa']:.1f} mm</div>
          <div class="kpi-sub">Registrada em: {row_chuva['data'].strftime('%d/%m/%Y')}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.divider()

tab1, tab2, tab3, tab4 = st.tabs([
    "📈 Temperaturas",
    "🌧️ Precipitação Diária",
    "💨 Vento & Radiação",
    "🔮 Previsão 7 Dias",
])

with tab1:
    fig_temp = go.Figure()
    fig_temp.add_trace(go.Scatter(
        x=df_cid["data"], y=df_cid["temperature_2m_max"],
        name="Máxima (°C)", line=dict(color="#ef4444", width=2)
    ))
    fig_temp.add_trace(go.Scatter(
        x=df_cid["data"], y=df_cid["temperature_2m_mean"],
        name="Média (°C)", line=dict(color="#f59e0b", width=1.5, dash="dot")
    ))
    fig_temp.add_trace(go.Scatter(
        x=df_cid["data"], y=df_cid["temperature_2m_min"],
        name="Mínima (°C)", line=dict(color="#3b82f6", width=2)
    ))
    fig_temp.update_layout(
        title=dict(text=f"Variação Térmica Diária ({ano_sel})", y=0.96),
        template="plotly_dark",
        paper_bgcolor="#0e1117",
        plot_bgcolor="#0e1117",
        height=400,
        margin=dict(l=10, r=10, t=75, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    st.plotly_chart(fig_temp, use_container_width=True)

with tab2:
    fig_chuva = go.Figure()
    fig_chuva.add_trace(go.Bar(
        x=df_cid["data"], y=df_cid["chuva_ativa"],
        name=f"Chuva ({fonte_chuva})", marker_color="#06b6d4"
    ))
    fig_chuva.update_layout(
        title=f"Precipitação Diária em {cidade_sel} ({ano_sel}) — {fonte_chuva}",
        template="plotly_dark",
        paper_bgcolor="#0e1117",
        plot_bgcolor="#0e1117",
        height=380,
        margin=dict(l=10, r=10, t=55, b=10),
    )
    st.plotly_chart(fig_chuva, use_container_width=True)

with tab3:
    fig_vr = go.Figure()
    fig_vr.add_trace(go.Scatter(
        x=df_cid["data"], y=df_cid["wind_speed_10m_max"],
        name="Vento Máx (km/h)", line=dict(color="#22c55e", width=1.8)
    ))
    fig_vr.update_layout(
        title=f"Velocidade Máxima do Vento ({ano_sel})",
        template="plotly_dark",
        paper_bgcolor="#0e1117",
        plot_bgcolor="#0e1117",
        height=350,
        margin=dict(l=10, r=10, t=55, b=10),
    )
    st.plotly_chart(fig_vr, use_container_width=True)

with tab4:
    config_prev = {
        "Máx (°C)": st.column_config.NumberColumn(format="%.1f"),
        "Mín (°C)": st.column_config.NumberColumn(format="%.1f"),
        "Chuva (mm)": st.column_config.NumberColumn(format="%.1f"),
        "Chance Chuva (%)": st.column_config.NumberColumn(format="%.0f%%"),
        "Vento Máx (km/h)": st.column_config.NumberColumn(format="%.1f"),
    }
    df_prev_local = carregar_previsao_local()
    if df_prev_local is not None:
        df_prev_cid = df_prev_local[df_prev_local["codigo_ibge"] == info_cidade["codigo_ibge"]].copy()
        if not df_prev_cid.empty:
            atualizado_em = df_prev_cid["atualizado_em"].iloc[0] if "atualizado_em" in df_prev_cid.columns else ""
            df_prev_cid = df_prev_cid.sort_values("data")
            df_prev_cid["data"] = pd.to_datetime(df_prev_cid["data"]).dt.strftime("%d/%m/%Y")
            tabela_prev = df_prev_cid[[
                "data", "temperature_2m_max", "temperature_2m_min",
                "precipitation_sum", "precipitation_probability_max", "wind_speed_10m_max"
            ]].copy()
            tabela_prev.columns = ["Data", "Máx (°C)", "Mín (°C)", "Chuva (mm)", "Chance Chuva (%)", "Vento Máx (km/h)"]
            if atualizado_em:
                st.caption(f"🤖 Previsão atualizada automaticamente pelo robô em: **{atualizado_em}** (horário de Brasília)")
            st.dataframe(tabela_prev, use_container_width=True, hide_index=True, column_config=config_prev)
        else:
            st.info("Previsão não encontrada para este município no arquivo local.")
    else:
        try:
            df_prev = buscar_previsao_7dias(float(info_cidade["latitude"]), float(info_cidade["longitude"]))
            df_prev.columns = ["Data", "Máx (°C)", "Mín (°C)", "Chuva (mm)", "Chance Chuva (%)", "Vento Máx (km/h)"]
            st.dataframe(df_prev, use_container_width=True, hide_index=True, column_config=config_prev)
        except Exception as erro:
            st.error(f"Não foi possível carregar a previsão ao vivo: {erro}")

st.divider()

meses_presentes = sorted(df_cid["mes"].unique())
mes_sel = st.selectbox(
    "Escolha o mês para visualizar os dias:",
    meses_presentes,
    index=len(meses_presentes) - 1,
    format_func=lambda m: MESES_PT[m],
)

df_mes = df_cid[df_cid["mes"] == mes_sel].copy()
nome_mes = MESES_PT[mes_sel]

st.markdown(
    f'<div class="month-banner">🌧️ Total de Chuva em {nome_mes} ({fonte_chuva}): <strong>{df_mes["chuva_ativa"].sum():.1f} mm</strong></div>',
    unsafe_allow_html=True,
)
st.markdown(
    f'<div class="month-banner">🌡️ Máxima no Mês: <strong>{df_mes["temperature_2m_max"].max():.1f} °C</strong></div>',
    unsafe_allow_html=True,
)
st.markdown(
    f'<div class="month-banner">❄️ Mínima no Mês: <strong>{df_mes["temperature_2m_min"].min():.1f} °C</strong></div>',
    unsafe_allow_html=True,
)

tabela = df_mes[[
    "data", "temperature_2m_max", "temperature_2m_min",
    "chuva_ativa", "temperature_2m_mean", "wind_speed_10m_max"
]].copy()
tabela["data"] = tabela["data"].dt.strftime("%d/%m/%Y")
tabela.columns = ["Data", "Temp. Máx (°C)", "Temp. Mín (°C)", "Chuva (mm)", "Temp. Média (°C)", "Vento Máx (km/h)"]

config_mes = {
    "Temp. Máx (°C)": st.column_config.NumberColumn(format="%.1f"),
    "Temp. Mín (°C)": st.column_config.NumberColumn(format="%.1f"),
    "Chuva (mm)": st.column_config.NumberColumn(format="%.1f"),
    "Temp. Média (°C)": st.column_config.NumberColumn(format="%.1f"),
    "Vento Máx (km/h)": st.column_config.NumberColumn(format="%.1f"),
}
st.dataframe(tabela, use_container_width=True, hide_index=True, column_config=config_mes)