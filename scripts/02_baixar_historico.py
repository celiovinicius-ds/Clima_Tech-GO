import csv
import gzip
import os
import time
from datetime import date, timedelta
import requests

os.makedirs("dados/historico/tmp", exist_ok=True)

with open("dados/municipios_goias.csv", "r", encoding="utf-8") as f:
    municipios = list(csv.DictReader(f))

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
variaveis = ",".join(lista_vars)
cabecalho = ["codigo_ibge", "nome_municipio", "time"] + lista_vars

TAMANHO_LOTE = 5
ANO_INICIO = 2000
ANO_FIM = date.today().year
limite_recente = date.today() - timedelta(days=5)
total_lotes = (len(municipios) - 1) // TAMANHO_LOTE + 1

for ano in range(ANO_INICIO, ANO_FIM + 1):
    arquivo_ano = f"dados/historico/clima_goias_{ano}.csv.gz"
    if os.path.exists(arquivo_ano):
        print(f"[PULANDO] {ano} já concluído.")
        continue

    data_ini = f"{ano}-01-01"
    data_fim = limite_recente.strftime("%Y-%m-%d") if ano == ANO_FIM else f"{ano}-12-31"
    print(f"\n=== Ano {ano} ({data_ini} até {data_fim}) ===")

    arquivos_lotes = []
    for i in range(0, len(municipios), TAMANHO_LOTE):
        num_lote = i // TAMANHO_LOTE + 1
        arquivo_lote = f"dados/historico/tmp/{ano}_lote_{num_lote:02d}.csv.gz"
        arquivos_lotes.append(arquivo_lote)

        if os.path.exists(arquivo_lote):
            print(f"  Lote {num_lote}/{total_lotes} já salvo (pulando)")
            continue

        lote = municipios[i : i + TAMANHO_LOTE]
        params = {
            "latitude": ",".join(c["latitude"] for c in lote),
            "longitude": ",".join(c["longitude"] for c in lote),
            "start_date": data_ini,
            "end_date": data_fim,
            "daily": variaveis,
            "models": "era5_seamless",
            "timezone": "America/Sao_Paulo",
        }

        for tentativa in range(3):
            resp = requests.get(url, params=params, timeout=90)
            if resp.status_code == 429:
                print("  Limite temporário (429). Aguardando 65s...")
                time.sleep(65)
                continue
            resp.raise_for_status()
            break
        else:
            raise RuntimeError("Limite diário/horário atingido! Rode novamente mais tarde.")

        dados = resp.json()
        if isinstance(dados, dict):
            dados = [dados]

        with gzip.open(arquivo_lote, "wt", newline="", encoding="utf-8") as gz:
            writer = csv.writer(gz)
            writer.writerow(cabecalho)
            for cid, bloco in zip(lote, dados):
                daily = bloco["daily"]
                for idx, dia in enumerate(daily["time"]):
                    writer.writerow(
                        [cid["codigo_ibge"], cid["nome"], dia]
                        + [daily[v][idx] for v in lista_vars]
                    )

        print(f"  Lote {num_lote}/{total_lotes} salvo!")
        time.sleep(15)

    # Junta todos os lotes do ano em um único arquivo anual
    total_linhas = 0
    with gzip.open(arquivo_ano, "wt", newline="", encoding="utf-8") as gz_out:
        writer = csv.writer(gz_out)
        writer.writerow(cabecalho)
        for arq_lote in arquivos_lotes:
            with gzip.open(arq_lote, "rt", encoding="utf-8") as gz_in:
                reader = csv.reader(gz_in)
                next(reader)  # pula cabeçalho repetido
                for linha in reader:
                    writer.writerow(linha)
                    total_linhas += 1

    print(f"[ANO COMPLETO] {arquivo_ano} -> {total_linhas} linhas")

print("\nColeta histórica 2000-2026 finalizada!")