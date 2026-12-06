import os
import pandas as pd

os.makedirs("dados", exist_ok=True)

url = "https://raw.githubusercontent.com/kelvins/municipios-brasileiros/main/csv/municipios.csv"
df = pd.read_csv(url)

# Código UF 52 = Goiás
goias = df[df["codigo_uf"] == 52][["codigo_ibge", "nome", "latitude", "longitude", "capital"]].copy()
goias = goias.sort_values("nome").reset_index(drop=True)

goias.to_csv("dados/municipios_goias.csv", index=False, encoding="utf-8")

print(f"Total de municípios de Goiás salvos: {len(goias)}")
print(goias.head(10).to_string(index=False))