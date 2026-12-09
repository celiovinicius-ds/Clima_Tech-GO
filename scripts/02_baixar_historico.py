import csv
import gzip
import math
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone

import openmeteo_requests
import requests_cache
from retry_requests import retry

# --- CONFIGURAÇÕES ---
ARQUIVO_MUNICIPIOS = "dados/municipios_goias.csv"
PASTA_SAIDA = "dados/historico"
PASTA_TMP = "dados/historico/tmp"

ANO_INICIO = 2000
ANO_FIM = date.today().year
CHUNK_SIZE = 50  # 5 lotes para as 246 cidades de Goiás
TIMEOUT_SEGUNDOS = 45

URL_ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"

VARIAVEIS_DIARIAS = [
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

COLUNAS_CSV = ["codigo_ibge", "municipio", "data"] + VARIAVEIS_DIARIAS


class CachedSessionComTimeout(requests_cache.CachedSession):
    def request(self, *args, **kwargs):
        kwargs.setdefault("timeout", TIMEOUT_SEGUNDOS)
        return super().request(*args, **kwargs)


def criar_cliente_openmeteo():
    cache_session = CachedSessionComTimeout(".cache", expire_after=3600)
    retry_session = retry(cache_session, retries=1, backoff_factor=0.5)
    return openmeteo_requests.Client(session=retry_session)


def carregar_municipios():
    municipios = []
    with open(ARQUIVO_MUNICIPIOS, mode="r", encoding="utf-8") as f:
        leitor = csv.DictReader(f)
        for linha in leitor:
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
    if val is None or math.isnan(val):
        return ""
    return f"{float(val):.2f}"


def baixar_lote(cliente, lote, data_inicio, data_fim, caminho_chunk):
    latitudes = [m["latitude"] for m in lote]
    longitudes = [m["longitude"] for m in lote]

    params = {
        "latitude": latitudes,
        "longitude": longitudes,
        "start_date": data_inicio,
        "end_date": data_fim,
        "daily": VARIAVEIS_DIARIAS,
        "models": "era5_seamless",
        "timezone": "America/Sao_Paulo",
    }

    tentativas_erro = 0
    while True:
        try:
            respostas = cliente.weather_api(URL_ARCHIVE, params=params)

            with gzip.open(caminho_chunk, mode="wt", encoding="utf-8", newline="") as gz:
                escritor = csv.writer(gz)
                escritor.writerow(COLUNAS_CSV)

                for municipio, resp in zip(lote, respostas):
                    daily = resp.Daily()
                    offset = resp.UtcOffsetSeconds()
                    inicio_ts = daily.Time() + offset
                    intervalo = daily.Interval()

                    matriz_vars = [
                        daily.Variables(idx).ValuesAsNumpy()
                        for idx in range(len(VARIAVEIS_DIARIAS))
                    ]
                    qtd_dias = len(matriz_vars[0])

                    for d in range(qtd_dias):
                        ts_dia = inicio_ts + d * intervalo
                        data_str = datetime.fromtimestamp(ts_dia, tz=timezone.utc).strftime("%Y-%m-%d")
                        valores = [formatar_valor(matriz_vars[v][d]) for v in range(len(VARIAVEIS_DIARIAS))]
                        escritor.writerow([municipio["codigo_ibge"], municipio["nome"], data_str] + valores)

            return

        except Exception as e:
            msg = str(e)
            if "Daily" in msg:
                print("\n[LIMITE DIÁRIO] Cota de 24h da API atingida. Encerrando para continuar amanhã.", flush=True)
                sys.exit(0)
            elif "Hourly" in msg:
                print("\n[LIMITE POR HORA] Cota horária atingida. Aguardando 1 hora (3605s)...", flush=True)
                time.sleep(3605)
            elif "Minutely" in msg or "429" in msg:
                print("\n[LIMITE POR MINUTO / 429] Aguardando 65 segundos...", flush=True)
                time.sleep(65)
            else:
                tentativas_erro += 1
                print(f"\n[ERRO] {msg}", flush=True)
                if tentativas_erro >= 5:
                    print("Muitos erros seguidos neste lote. Encerrando.", flush=True)
                    sys.exit(1)
                print("Tentando novamente em 10 segundos...", flush=True)
                time.sleep(10)


def consolidar_ano(ano, total_lotes, caminho_final):
    total_linhas = 0
    with gzip.open(caminho_final, mode="wt", encoding="utf-8", newline="") as gz_out:
        escritor = csv.writer(gz_out)
        escritor.writerow(COLUNAS_CSV)

        for num in range(1, total_lotes + 1):
            caminho_chunk = os.path.join(PASTA_TMP, f"{ano}_chunk_{num:02d}.csv.gz")
            with gzip.open(caminho_chunk, mode="rt", encoding="utf-8", newline="") as gz_in:
                leitor = csv.reader(gz_in)
                next(leitor, None)  # pula o cabeçalho do chunk
                for linha in leitor:
                    escritor.writerow(linha)
                    total_linhas += 1

    print(f"[ANO COMPLETO] {caminho_final} -> {total_linhas} linhas", flush=True)


def main():
    os.makedirs(PASTA_SAIDA, exist_ok=True)
    os.makedirs(PASTA_TMP, exist_ok=True)

    municipios = carregar_municipios()
    lotes = list(dividir_em_lotes(municipios, CHUNK_SIZE))
    total_lotes = len(lotes)

    cliente = criar_cliente_openmeteo()
    limite_recente = date.today() - timedelta(days=2)

    for ano in range(ANO_INICIO, ANO_FIM + 1):
        caminho_final = os.path.join(PASTA_SAIDA, f"clima_goias_{ano}.csv.gz")

        if os.path.exists(caminho_final):
            print(f"[PULANDO] {ano} já concluído.", flush=True)
            continue

        data_inicio = f"{ano}-01-01"
        if ano == ANO_FIM:
            data_fim = limite_recente.strftime("%Y-%m-%d")
        else:
            data_fim = f"{ano}-12-31"

        print(f"\n=== Ano {ano} ({data_inicio} até {data_fim}) ===", flush=True)

        for num, lote in enumerate(lotes, start=1):
            caminho_chunk = os.path.join(PASTA_TMP, f"{ano}_chunk_{num:02d}.csv.gz")

            if os.path.exists(caminho_chunk):
                print(f"  Lote {num}/{total_lotes} já salvo (pulando)", flush=True)
                continue

            print(f"  Baixando lote {num}/{total_lotes}... ", end="", flush=True)
            baixar_lote(cliente, lote, data_inicio, data_fim, caminho_chunk)
            print("Salvo!", flush=True)
            time.sleep(2)

        consolidar_ano(ano, total_lotes, caminho_final)


if __name__ == "__main__":
    main()