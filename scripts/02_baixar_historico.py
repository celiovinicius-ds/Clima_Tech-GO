import csv
import gzip
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone

import openmeteo_requests
import requests_cache
from retry_requests import retry

os.makedirs("dados/historico/tmp", exist_ok=True)

with open("dados/municipios_goias.csv", "r", encoding="utf-8") as f:
    municipios = list(csv.DictReader(f))

cache_session = requests_cache.CachedSession(".cache", expire_after=3600)
retry_session = retry(cache_session, retries=1, backoff_factor=0.5)
openmeteo = openmeteo_requests.Client(session=retry_session)

url = "https://archive-api.open-meteo.com/v1/archive"
lista_vars = [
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
cabecalho = ["codigo_ibge", "nome_municipio", "time"] + lista_vars

CHUNK_SIZE = 50
ANO_INICIO = 2000
ANO_FIM = date.today().year
limite_recente = date.today() - timedelta(days=5)
total_lotes = (len(municipios) - 1) // CHUNK_SIZE + 1

for ano in range(ANO_INICIO, ANO_FIM + 1):
    arquivo_ano = f"dados/historico/clima_goias_{ano}.csv.gz"
    if os.path.exists(arquivo_ano):
        print(f"[PULANDO] {ano} já concluído.", flush=True)
        continue

    data_ini = f"{ano}-01-01"
    data_fim = limite_recente.strftime("%Y-%m-%d") if ano == ANO_FIM else f"{ano}-12-31"
    print(f"\n=== Ano {ano} ({data_ini} até {data_fim}) ===", flush=True)

    arquivos_chunks = []
    for i in range(0, len(municipios), CHUNK_SIZE):
        num_lote = i // CHUNK_SIZE + 1
        arquivo_chunk = f"dados/historico/tmp/{ano}_chunk_{num_lote:02d}.csv.gz"
        arquivos_chunks.append(arquivo_chunk)

        if os.path.exists(arquivo_chunk):
            print(f"  Lote {num_lote}/{total_lotes} já salvo (pulando)", flush=True)
            continue

        lote = municipios[i : i + CHUNK_SIZE]
        params = {
            "latitude": [float(c["latitude"]) for c in lote],
            "longitude": [float(c["longitude"]) for c in lote],
            "start_date": data_ini,
            "end_date": data_fim,
            "daily": lista_vars,
            "models": "era5_seamless",
            "timezone": "America/Sao_Paulo",
        }

        print(f"  Baixando lote {num_lote}/{total_lotes}...", end=" ", flush=True)
        while True:
            try:
                responses = openmeteo.weather_api(url, params=params, timeout=45)
                break
            except Exception as erro:
                msg = str(erro)
                if "Daily" in msg:
                    print("\n[PARADO] Cota diária (24h) da Open-Meteo atingida. Tente novamente amanhã!", flush=True)
                    sys.exit(0)
                elif "Hourly" in msg:
                    print("\n  Cota horária atingida (429 Hourly). Aguardando 1 hora (3605s)...", flush=True)
                    time.sleep(3605)
                elif "Minutely" in msg or "429" in msg:
                    print("\n  Limite por minuto atingido (429 Minutely). Aguardando 65s...", flush=True)
                    time.sleep(65)
                elif "Timeout" in msg or "timed out" in msg or "Connection" in msg:
                    print("\n  Conexão oscilou (timeout). Tentando novamente em 10s...", flush=True)
                    time.sleep(10)
                else:
                    raise

        with gzip.open(arquivo_chunk, "wt", newline="", encoding="utf-8") as gz:
            writer = csv.writer(gz)
            writer.writerow(cabecalho)

            for cid, response in zip(lote, responses):
                daily = response.Daily()
                offset = response.UtcOffsetSeconds()
                inicio_ts = daily.Time()
                fim_ts = daily.TimeEnd()
                passo = daily.Interval()

                datas = [
                    datetime.fromtimestamp(ts + offset, tz=timezone.utc).strftime("%Y-%m-%d")
                    for ts in range(inicio_ts, fim_ts, passo)
                ]
                colunas_vals = [
                    daily.Variables(idx).ValuesAsNumpy()
                    for idx in range(len(lista_vars))
                ]

                for idx_dia, dia_str in enumerate(datas):
                    valores = [round(float(col[idx_dia]), 2) for col in colunas_vals]
                    writer.writerow([cid["codigo_ibge"], cid["nome"], dia_str] + valores)

        print("Salvo!", flush=True)
        time.sleep(2)

    total_linhas = 0
    with gzip.open(arquivo_ano, "wt", newline="", encoding="utf-8") as gz_out:
        writer = csv.writer(gz_out)
        writer.writerow(cabecalho)
        for arq_chunk in arquivos_chunks:
            with gzip.open(arq_chunk, "rt", encoding="utf-8") as gz_in:
                reader = csv.reader(gz_in)
                next(reader)
                for linha in reader:
                    writer.writerow(linha)
                    total_linhas += 1

    print(f"[ANO COMPLETO] {arquivo_ano} -> {total_linhas} linhas", flush=True)

print("\nColeta histórica 2000-2026 finalizada!", flush=True)