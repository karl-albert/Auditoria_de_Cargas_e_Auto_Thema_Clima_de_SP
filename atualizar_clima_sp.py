import json
import os
import sys
import urllib.request
from google.cloud import bigquery
from google.oauth2 import service_account

OPEN_METEO_URL = (
    "https://api.open-meteo.com/v1/forecast"
    "?latitude=-23.5505&longitude=-46.6333"
    "&current=weather_code,temperature_2m,precipitation,rain,showers"
    "&timezone=America/Sao_Paulo"
)

CODIGOS_CHUVA = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99}

PROJECT_ID = os.environ.get("GCP_PROJECT_ID", "mercado-livre-2026-historico")
DATASET_ID = os.environ.get("DATASET_ID", "ML_Cidades")
TABLE_ID = os.environ.get("TABLE_ID", "Dim_Clima_SP")


def fetch_clima_sp() -> dict:
    req = urllib.request.Request(
        OPEN_METEO_URL,
        headers={"Accept-Encoding": "identity", "User-Agent": "ML-Cidades-Clima/1.0"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    atual = data["current"]
    weather_code = int(atual["weather_code"])
    precipitation = float(atual.get("precipitation", 0.0) or 0.0)
    rain = float(atual.get("rain", 0.0) or 0.0)
    showers = float(atual.get("showers", 0.0) or 0.0)

    eh_chuva = (
        weather_code in CODIGOS_CHUVA
        or precipitation > 0
        or rain > 0
        or showers > 0
    )

    return {
        "weather_code": weather_code,
        "temperature_2m": float(atual["temperature_2m"]),
        "precipitation": precipitation,
        "rain": rain,
        "showers": showers,
        "eh_chuva": eh_chuva,
        "atualizado_em": str(atual["time"]),
    }


def upload_to_bigquery(row: dict) -> None:
    sa_key_raw = os.environ.get("GCP_SA_KEY")
    if not sa_key_raw:
        raise RuntimeError("Variavel de ambiente GCP_SA_KEY nao definida.")

    sa_info = json.loads(sa_key_raw)
    credentials = service_account.Credentials.from_service_account_info(sa_info)
    client = bigquery.Client(project=PROJECT_ID, credentials=credentials)

    table_ref = f"{PROJECT_ID}.{DATASET_ID}.{TABLE_ID}"
    schema = [
        bigquery.SchemaField("weather_code", "INT64"),
        bigquery.SchemaField("temperature_2m", "FLOAT64"),
        bigquery.SchemaField("precipitation", "FLOAT64"),
        bigquery.SchemaField("rain", "FLOAT64"),
        bigquery.SchemaField("showers", "FLOAT64"),
        bigquery.SchemaField("eh_chuva", "BOOL"),
        bigquery.SchemaField("atualizado_em", "STRING"),
    ]

    job_config = bigquery.LoadJobConfig(
        schema=schema,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
    )

    job = client.load_table_from_json([row], table_ref, job_config=job_config)
    job.result()
    print(f"OK: {table_ref} atualizado -> {row}")


def main() -> int:
    row = fetch_clima_sp()
    upload_to_bigquery(row)
    return 0


if __name__ == "__main__":
    sys.exit(main())
