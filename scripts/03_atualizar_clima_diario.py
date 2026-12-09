import csv
import gzip
import os
import time
from datetime import date, datetime, timedelta, timezone

import requests

# --- CONFIGURAÇÕES ---
ARQUIVO_MUNICIPIOS = "dados/municipios_goias.csv"
PASTA_HISTORICO = "dados/historico"
ARQUIVO_PREVISAO = "dados/previsao_7dias.csv"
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
    "codigo_ibge",
    "municipio",
    "data",
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "precipitation_probability_max",
    "wind_speed_10m_max",
    "atualizado_em",
]


def carregar_municipios():
    municipios = []
    with open(ARQUIVO_MUNICIPIOS, mode="r", encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            municipios.append({
                "codigo_ibge": linha["codigo_ibge"],
                "nome": linha["nome"],
                "latitude": linha["latitude"],
                "longitude": linha["longitude"],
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
                print(f"    [429] Limite momentâneo. Aguardando {espera}s...", flush=True)
                time.sleep(espera)
                continue
            resp.raise_for_status()
            dados = resp.json()
            return [dados] if isinstance(dados, dict) else dados
        except requests.exceptions.RequestException as erro:
            if tentativa == tentativas:
                raise
            espera = 5 * tentativa
            print(f"    [Tentativa {tentativa}/{tentativas}] Oscilação de rede ({erro}). Tentando de novo em {espera}s...", flush=True)
            time.sleep(espera)


def buscar_forecast_e_passado_recente(municipios, hoje):
    """Baixa 7 dias de previsão + últimos 7 dias para preencher lacunas provisórias."""
    fuso_br = timezone(timedelta(hours=-3))
    agora_br = datetime.now(fuso_br).strftime("%d/%m/%Y %H:%M")

    linhas_previsao = []
    provisorio = {}  # {(codigo_ibge, data): [10 valores]}

    lotes = list(dividir_em_lotes(municipios, CHUNK_SIZE))
    for i, lote in enumerate(lotes, start=1):
        print(f"  [Forecast] Lote {i}/{len(lotes)}...", flush=True)
        params = {
            "latitude": ",".join(m["latitude"] for m in lote),
            "longitude": ",".join(m["longitude"] for m in lote),
            "daily": ",".join(VARIAVEIS_FORECAST),
            "past_days": 7,
            "forecast_days": 7,
            "timezone": "America/Sao_Paulo",
        }
        dados_lote = requisitar_json(URL_FORECAST, params)

        for mun, item in zip(lote, dados_lote):
            daily = item["daily"]
            datas = daily["time"]

            for idx, data_str in enumerate(datas):
                data_obj = date.fromisoformat(data_str)

                if data_obj >= hoje:
                    linhas_previsao.append([
                        mun["codigo_ibge"],
                        mun["nome"],
                        data_str,
                        formatar_valor(daily["temperature_2m_max"][idx]),
                        formatar_valor(daily["temperature_2m_min"][idx]),
                        formatar_valor(daily["precipitation_sum"][idx]),
                        formatar_valor(daily["precipitation_probability_max"][idx]),
                        formatar_valor(daily["wind_speed_10m_max"][idx]),
                        agora_br,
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
    """Consulta os últimos dias na API histórica oficial (era5_seamless)."""
    oficial = {}  # {(codigo_ibge, data): [10 valores]}
    lotes = list(dividir_em_lotes(municipios, CHUNK_SIZE))

    for i, lote in enumerate(lotes, start=1):
        print(f"  [Oficial ERA5] Lote {i}/{len(lotes)}...", flush=True)
        params = {
            "latitude": ",".join(m["latitude"] for m in lote),
            "longitude": ",".join(m["longitude"] for m in lote),
            "start_date": inicio_janela.strftime("%Y-%m-%d"),
            "end_date": fim_oficial.strftime("%Y-%m-%d"),
            "daily": ",".join(VARIAVEIS_HISTORICO),
            "models": "era5_seamless",
            "timezone": "America/Sao_Paulo",
        }
        dados_lote = requisitar_json(URL_ARCHIVE, params)

        for mun, item in zip(lote, dados_lote):
            daily = item["daily"]
            datas = daily["time"]

            for idx, data_str in enumerate(datas):
                if daily["temperature_2m_max"][idx] is not None:
                    valores = [formatar_valor(daily[v][idx]) for v in VARIAVEIS_HISTORICO]
                    oficial[(mun["codigo_ibge"], data_str)] = valores

        time.sleep(1.5)

    return oficial


def atualizar_arquivo_ano(ano, municipios_map, provisorio, oficial):
    caminho = os.path.join(PASTA_HISTORICO, f"clima_goias_{ano}.csv.gz")
    registros = {}  # {(codigo_ibge, data): [10 valores]}

    if os.path.exists(caminho):
        with gzip.open(caminho, mode="rt", encoding="utf-8", newline="") as gz:
            leitor = csv.reader(gz)
            next(leitor, None)
            for linha in leitor:
                if len(linha) >= 13:
                    registros[(linha[0], linha[2])] = linha[3:13]

    for (cod, data_str), valores in provisorio.items():
        if data_str.startswith(f"{ano}-") and (cod, data_str) not in oficial:
            registros[(cod, data_str)] = valores

    for (cod, data_str), valores in oficial.items():
        if data_str.startswith(f"{ano}-"):
            registros[(cod, data_str)] = valores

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
    hoje = datetime.now(fuso_br).date()

    municipios = carregar_municipios()
    municipios_map = {m["codigo_ibge"]: m["nome"] for m in municipios}

    provisorio = buscar_forecast_e_passado_recente(municipios, hoje)

    inicio_janela = hoje - timedelta(days=14)
    fim_oficial = hoje - timedelta(days=2)
    oficial = buscar_oficial_recente(municipios, inicio_janela, fim_oficial)

    anos_para_atualizar = sorted({inicio_janela.year, hoje.year})
    for ano in anos_para_atualizar:
        atualizar_arquivo_ano(ano, municipios_map, provisorio, oficial)


if __name__ == "__main__":
    main()