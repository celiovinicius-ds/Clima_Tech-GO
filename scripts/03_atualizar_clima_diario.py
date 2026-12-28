import csv
import gzip
import os
import time
from datetime import date, datetime, timedelta, timezone

import numpy as np
import requests
import xarray as xr

# --- CONFIGURAÇÕES ---
ARQUIVO_MUNICIPIOS = "dados/municipios_goias.csv"
PASTA_HISTORICO = "dados/historico"
ARQUIVO_PREVISAO = "dados/previsao_7dias.csv"
ARQUIVO_ATUAL = "dados/clima_atual.csv"
CHUNK_SIZE = 50

URL_FORECAST = "https://api.open-meteo.com/v1/forecast"
URL_ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"

VARIAVEIS_HISTORICO = [
    "temperature_2m_max",
    "temperature_2m_min",
    "temperature_2m_mean",
    "apparent_temperature_max",
    "apparent_temperature_min",
    "precipitation_sum",
    "rain_sum",
    "precipitation_hours",
    "wind_speed_10m_max",
    "shortwave_radiation_sum",
]

VARIAVEIS_FORECAST = VARIAVEIS_HISTORICO + ["precipitation_probability_max"]

COLUNAS_HISTORICO = ["codigo_ibge", "municipio", "data"] + VARIAVEIS_HISTORICO
COLUNAS_PREVISAO = [
    "codigo_ibge", "municipio", "data",
    "temperature_2m_max", "temperature_2m_min",
    "precipitation_sum", "precipitation_probability_max",
    "wind_speed_10m_max", "atualizado_em",
]
COLUNAS_ATUAL = [
    "codigo_ibge", "municipio", "temperature_2m", "apparent_temperature",
    "relative_humidity_2m", "precipitation", "precipitation_probability",
    "weather_code", "wind_speed_10m", "atualizado_em",
]


def carregar_municipios():
    municipios = []
    with open(ARQUIVO_MUNICIPIOS, mode="r", encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            municipios.append({
                "codigo_ibge": linha["codigo_ibge"],
                "nome": linha["nome"],
                "latitude": float(linha["latitude"]),
                "longitude": float(linha["longitude"]),
            })
    return municipios


def dividir_em_lotes(lista, tamanho):
    for i in range(0, len(lista), tamanho):
        yield lista[i : i + tamanho]


def formatar_valor(val):
    if val is None:
        return ""
    return f"{float(val):.2f}"


def requisitar_json(url, params, tentativas=4, timeout=45):
    for tentativa in range(1, tentativas + 1):
        try:
            resp = requests.get(url, params=params, timeout=timeout)
            if resp.status_code == 429:
                espera = 15 * tentativa
                print(f"    [429] Aguardando {espera}s...", flush=True)
                time.sleep(espera)
                continue
            resp.raise_for_status()
            dados = resp.json()
            return [dados] if isinstance(dados, dict) else dados
        except requests.exceptions.RequestException as erro:
            if tentativa == tentativas:
                raise
            espera = 5 * tentativa
            print(f"    [Tentativa {tentativa}/{tentativas}] Oscilação ({erro}). Retentando em {espera}s...", flush=True)
            time.sleep(espera)


def atualizar_clima_atual(municipios, agora_br_str):
    """Baixa o Tempo Agora das 246 cidades (executa rápido, em ~5s)."""
    linhas = []
    lotes = list(dividir_em_lotes(municipios, CHUNK_SIZE))
    for i, lote in enumerate(lotes, start=1):
        print(f"  [Tempo Agora] Lote {i}/{len(lotes)}...", flush=True)
        params = {
            "latitude": ",".join(str(m["latitude"]) for m in lote),
            "longitude": ",".join(str(m["longitude"]) for m in lote),
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
            "hourly": "precipitation_probability",
            "forecast_hours": 1,
            "timezone": "America/Sao_Paulo",
        }
        dados_lote = requisitar_json(URL_FORECAST, params)
        for mun, item in zip(lote, dados_lote):
            cur = item.get("current", {})
            prob = ""
            hourly = item.get("hourly", {})
            if hourly.get("precipitation_probability"):
                val_p = hourly["precipitation_probability"][0]
                prob = "" if val_p is None else f"{float(val_p):.0f}"

            linhas.append([
                mun["codigo_ibge"],
                mun["nome"],
                formatar_valor(cur.get("temperature_2m")),
                formatar_valor(cur.get("apparent_temperature")),
                formatar_valor(cur.get("relative_humidity_2m")),
                formatar_valor(cur.get("precipitation")),
                prob,
                cur.get("weather_code", ""),
                formatar_valor(cur.get("wind_speed_10m")),
                agora_br_str,
            ])
        time.sleep(1.0)

    with open(ARQUIVO_ATUAL, mode="w", encoding="utf-8", newline="") as f:
        escritor = csv.writer(f)
        escritor.writerow(COLUNAS_ATUAL)
        escritor.writerows(linhas)
    print(f"[TEMPO AGORA SALVO] {ARQUIVO_ATUAL} -> {len(linhas)} cidades", flush=True)


def buscar_forecast_e_passado_recente(municipios, hoje, agora_br_str):
    linhas_previsao = []
    provisorio = {}
    lotes = list(dividir_em_lotes(municipios, CHUNK_SIZE))
    for i, lote in enumerate(lotes, start=1):
        print(f"  [Forecast] Lote {i}/{len(lotes)}...", flush=True)
        params = {
            "latitude": ",".join(str(m["latitude"]) for m in lote),
            "longitude": ",".join(str(m["longitude"]) for m in lote),
            "daily": ",".join(VARIAVEIS_FORECAST),
            "past_days": 7,
            "forecast_days": 7,
            "timezone": "America/Sao_Paulo",
        }
        dados_lote = requisitar_json(URL_FORECAST, params)
        for mun, item in zip(lote, dados_lote):
            daily = item["daily"]
            for idx, data_str in enumerate(daily["time"]):
                data_obj = date.fromisoformat(data_str)
                if data_obj >= hoje:
                    linhas_previsao.append([
                        mun["codigo_ibge"], mun["nome"], data_str,
                        formatar_valor(daily["temperature_2m_max"][idx]),
                        formatar_valor(daily["temperature_2m_min"][idx]),
                        formatar_valor(daily["precipitation_sum"][idx]),
                        formatar_valor(daily["precipitation_probability_max"][idx]),
                        formatar_valor(daily["wind_speed_10m_max"][idx]),
                        agora_br_str,
                    ])
                if data_obj <= hoje:
                    valores = [formatar_valor(daily[v][idx]) for v in VARIAVEIS_HISTORICO]
                    if valores[0] != "":
                        provisorio[(mun["codigo_ibge"], data_str)] = valores
        time.sleep(1.5)

    with open(ARQUIVO_PREVISAO, mode="w", encoding="utf-8", newline="") as f:
        escritor = csv.writer(f)
        escritor.writerow(COLUNAS_PREVISAO)
        escritor.writerows(linhas_previsao)
    print(f"[PREVISÃO SALVA] {ARQUIVO_PREVISAO} -> {len(linhas_previsao)} linhas", flush=True)
    return provisorio


def buscar_oficial_recente(municipios, inicio_janela, fim_oficial):
    oficial = {}
    lotes = list(dividir_em_lotes(municipios, CHUNK_SIZE))
    for i, lote in enumerate(lotes, start=1):
        print(f"  [Oficial ERA5] Lote {i}/{len(lotes)}...", flush=True)
        params = {
            "latitude": ",".join(str(m["latitude"]) for m in lote),
            "longitude": ",".join(str(m["longitude"]) for m in lote),
            "start_date": inicio_janela.strftime("%Y-%m-%d"),
            "end_date": fim_oficial.strftime("%Y-%m-%d"),
            "daily": ",".join(VARIAVEIS_HISTORICO),
            "models": "era5_seamless",
            "timezone": "America/Sao_Paulo",
        }
        dados_lote = requisitar_json(URL_ARCHIVE, params)
        for mun, item in zip(lote, dados_lote):
            daily = item["daily"]
            for idx, data_str in enumerate(daily["time"]):
                if daily["temperature_2m_max"][idx] is not None:
                    valores = [formatar_valor(daily[v][idx]) for v in VARIAVEIS_HISTORICO]
                    oficial[(mun["codigo_ibge"], data_str)] = valores
        time.sleep(1.5)
    return oficial


def buscar_merge_recente(municipios, inicio_janela, hoje):
    chuva_merge = {}
    codigos = [m["codigo_ibge"] for m in municipios]
    lats = np.array([m["latitude"] for m in municipios], dtype=float)
    lons_orig = np.array([m["longitude"] for m in municipios], dtype=float)
    lats_da = xr.DataArray(lats, dims="cidade")
    dias_ok = 0

    d = inicio_janela
    while d <= hoje:
        nome_arq = f"MERGE_CPTEC_{d.strftime('%Y%m%d')}.grib2"
        url = f"https://ftp.cptec.inpe.br/modelos/tempo/MERGE/GPM/DAILY/{d.year}/{d.month:02d}/{nome_arq}"
        caminho_tmp = f"/tmp/{nome_arq}"
        try:
            r = requests.get(url, timeout=25)
            if r.status_code == 200:
                with open(caminho_tmp, "wb") as f:
                    f.write(r.content)
                ds = xr.open_dataset(caminho_tmp, engine="cfgrib", backend_kwargs={"indexpath": ""})
                var_nome = list(ds.data_vars)[0]
                lons_busca = lons_orig + 360.0 if float(ds.longitude.max()) > 180 else lons_orig
                lons_da = xr.DataArray(lons_busca, dims="cidade")
                vals = ds[var_nome].sel(latitude=lats_da, longitude=lons_da, method="nearest").values
                ds.close()
                os.remove(caminho_tmp)
                data_str = d.strftime("%Y-%m-%d")
                for cod, val in zip(codigos, vals):
                    v = 0.0 if (np.isnan(val) or val < 0) else float(val)
                    chuva_merge[(cod, data_str)] = f"{v:.2f}"
                dias_ok += 1
        except Exception as e:
            if os.path.exists(caminho_tmp):
                os.remove(caminho_tmp)
            print(f"  [MERGE] {d} indisponível ({e})", flush=True)
        d += timedelta(days=1)

    print(f"[MERGE/INPE] {dias_ok} dias recentes obtidos com sucesso.", flush=True)
    return chuva_merge


def atualizar_arquivo_ano(ano, municipios_map, provisorio, oficial, chuva_merge):
    caminho = os.path.join(PASTA_HISTORICO, f"clima_goias_{ano}.csv.gz")
    registros = {}
    idx_chuva = VARIAVEIS_HISTORICO.index("precipitation_sum")

    if os.path.exists(caminho):
        with gzip.open(caminho, mode="rt", encoding="utf-8", newline="") as gz:
            for row in csv.DictReader(gz):
                cod = row["codigo_ibge"]
                data_str = (row.get("data") or row.get("time") or "")[:10]
                registros[(cod, data_str)] = [row.get(v, "") for v in VARIAVEIS_HISTORICO]

    chuva_anterior = {k: v[idx_chuva] for k, v in registros.items()}

    for (cod, data_str), valores in provisorio.items():
        if data_str.startswith(f"{ano}-") and (cod, data_str) not in oficial:
            registros[(cod, data_str)] = list(valores)

    for (cod, data_str), valores in oficial.items():
        if data_str.startswith(f"{ano}-"):
            registros[(cod, data_str)] = list(valores)

    for key in list(registros.keys()):
        if key in chuva_merge:
            registros[key][idx_chuva] = chuva_merge[key]
        elif key in chuva_anterior and key in oficial and chuva_anterior[key] != "":
            registros[key][idx_chuva] = chuva_anterior[key]

    chaves_ordenadas = sorted(registros.keys(), key=lambda x: (x[0], x[1]))
    with gzip.open(caminho, mode="wt", encoding="utf-8", newline="") as gz:
        escritor = csv.writer(gz)
        escritor.writerow(COLUNAS_HISTORICO)
        for cod, data_str in chaves_ordenadas:
            escritor.writerow([cod, municipios_map[cod], data_str] + registros[(cod, data_str)])
    print(f"[HISTÓRICO ATUALIZADO] {caminho} -> {len(chaves_ordenadas)} linhas", flush=True)


def main():
    os.makedirs(PASTA_HISTORICO, exist_ok=True)
    fuso_br = timezone(timedelta(hours=-3))
    agora_br = datetime.now(fuso_br)
    agora_br_str = agora_br.strftime("%d/%m/%Y %H:%M")
    hoje = agora_br.date()

    municipios = carregar_municipios()
    municipios_map = {m["codigo_ibge"]: m["nome"] for m in municipios}

    # Sempre atualiza o Tempo Agora (rápido, roda de 1 em 1h)
    atualizar_clima_atual(municipios, agora_br_str)

    # Atualiza Previsão 7d + ERA5 + MERGE/INPE só às 00h, 06h, 12h e 18h (ou se faltar o arquivo)
    rodar_completo = (agora_br.hour in {0, 6, 12, 18}) or (not os.path.exists(ARQUIVO_PREVISAO))
    if not rodar_completo:
        print(f"[MODO RÁPIDO] Hora {agora_br.hour:02d}h BRT: apenas Tempo Agora atualizado.", flush=True)
        return

    provisorio = buscar_forecast_e_passado_recente(municipios, hoje, agora_br_str)
    inicio_janela = hoje - timedelta(days=14)
    fim_oficial = hoje - timedelta(days=2)
    oficial = buscar_oficial_recente(municipios, inicio_janela, fim_oficial)
    chuva_merge = buscar_merge_recente(municipios, inicio_janela, hoje)

    for ano in sorted({inicio_janela.year, hoje.year}):
        atualizar_arquivo_ano(ano, municipios_map, provisorio, oficial, chuva_merge)


if __name__ == "__main__":
    main()