import csv
from datetime import datetime, timedelta
import json
import os
import urllib.request
import zipfile

# Intentar usar la zona horaria de España para evaluar la hora local real
try:
  from zoneinfo import ZoneInfo

  SPAIN_TZ = ZoneInfo("Europe/Madrid")
except Exception:
  SPAIN_TZ = None

# URL Oficial del GTFS de Renfe Cercanías
RENFE_GTFS_URL = (
    "https://ssl.renfe.com/ftransit/Fichero_CER_FOMENTO/fomento_transit.zip"
)
OUTPUT_JSON = "cercanias_valencia_schedule.json"

WEEKDAY_COLS = [
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
]

# Estaciones de la prolongación norte (Castelló - Vinaròs)
VINAROS_STATION_KEYWORDS = [
    "benicàssim",
    "benicasim",
    "orpesa",
    "oropesa",
    "torreblanca",
    "alcalà de xivert",
    "alcala de xivert",
    "benicarló",
    "benicarlo",
    "vinaròs",
    "vinaros",
]

# Estaciones del ramal sur Xàtiva - Alcoi (Línea 340 / C2)
ALCOI_STATION_KEYWORDS = [
    "genovés",
    "genoves",
    "el genovés",
    "el genoves",
    "benigànim",
    "beniganim",
    "la pobla del duc",
    "pobla del duc",
    "montaberner",
    "montaverner",
    "bufalí",
    "bufali",
    "albaida",
    "agullent",
    "ontinyent",
    "onteniente",
    "agres",
    "cocentaina",
    "alcoi",
    "alcoy",
]


def download_and_extract_gtfs():
  """Descarga y descomprime el paquete GTFS oficial de Renfe."""
  print(f"- Descargando paquete GTFS desde {RENFE_GTFS_URL}...")
  zip_path = "gtfs_latest.zip"
  try:
    req = urllib.request.Request(
        RENFE_GTFS_URL,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            )
        },
    )
    with (
        urllib.request.urlopen(req) as response,
        open(zip_path, "wb") as out_file,
    ):
      out_file.write(response.read())

    with zipfile.ZipFile(zip_path, "r") as zip_ref:
      zip_ref.extractall(".")
    print("  [OK] Descarga y descompresión completadas.")
  except Exception as e:
    print(f"⚠️ Error al descargar el GTFS: {e}")


def clean_dict_reader(f):
  reader = csv.DictReader(f)
  if reader.fieldnames:
    reader.fieldnames = [f.strip() for f in reader.fieldnames]
  for row in reader:
    if row:
      yield {k.strip(): (v.strip() if v else "") for k, v in row.items() if k}


def get_active_services_for_date(
    target_date, calendar_rows, calendar_dates_rows
):
  """Devuelve los service_id activos para una fecha concreta."""
  date_str = target_date.strftime("%Y%m%d")
  weekday_col = WEEKDAY_COLS[target_date.weekday()]
  services = set()

  # 1. Servicios base en calendar.txt (rango + día de la semana exacto)
  for row in calendar_rows:
    s_id = row.get("service_id", "")
    s_date = row.get("start_date", "")
    e_date = row.get("end_date", "") or s_date
    if s_id and s_date <= date_str <= e_date and row.get(weekday_col) == "1":
      services.add(s_id)

  # 2. Excepciones en calendar_dates.txt (1 = añadido, 2 = suprimido)
  for row in calendar_dates_rows:
    if row.get("date") == date_str:
      s_id = row.get("service_id", "")
      exc_type = row.get("exception_type", "")
      if exc_type == "1":
        services.add(s_id)
      elif exc_type == "2":
        services.discard(s_id)

  return services


def format_station_name(name):
  if not name:
    return ""
  EXACT_FIXES = {
      # Núcleo general y Vinaròs
      "valencia nord": "València Nord",
      "valencia-nord": "València Nord",
      "valencia estacio del nord": "València Nord",
      "valencia-estacio del nord": "València Nord",
      "valència estació del nord": "València Nord",
      "valencia sant isidre": "València Sant Isidre",
      "valencia cabanyal": "València-Cabanyal",
      "valencia-cabanyal": "València-Cabanyal",
      "castello de la plana": "Castelló de la Plana",
      "castellon de la plana": "Castelló de la Plana",
      "castello": "Castelló",
      "castellon": "Castelló",
      "xativa": "Xàtiva",
      "vinaros": "Vinaròs",
      "benicassim": "Benicàssim",
      "alcala de xivert": "Alcalà de Xivert",
      "alcalà de xivert": "Alcalà de Xivert",
      "benicarlo-peniscola": "Benicarló-Peñíscola",
      "benicarlo-peñiscola": "Benicarló-Peñíscola",
      "orpesa": "Orpesa / Oropesa del Mar",
      "oropesa del mar": "Orpesa / Oropesa del Mar",
      "xirivella-l'alter": "Xirivella-L'Alter",
      "xirivella-l alter": "Xirivella-L'Alter",
      "xirivella l'alter": "Xirivella-L'Alter",
      "alfafar-benetusser": "Alfafar-Benetússer",
      "alfafar-benetússer": "Alfafar-Benetússer",
      # Ramal Xàtiva - Alcoi
      "genoves": "El Genovés",
      "genovés": "El Genovés",
      "el genoves": "El Genovés",
      "el genovés": "El Genovés",
      "beniganim": "Benigànim",
      "benigànim": "Benigànim",
      "la pobla del duc": "La Pobla del Duc",
      "pobla del duc": "La Pobla del Duc",
      "montaberner": "Montaverner",
      "montaverner": "Montaverner",
      "bufali": "Bufali",
      "bufalí": "Bufali",
      "albaida": "Albaida",
      "agullent": "Agullent",
      "ontinyent": "Ontinyent",
      "onteniente": "Ontinyent",
      "agres": "Agres",
      "cocentaina": "Cocentaina",
      "alcoi": "Alcoi",
      "alcoy": "Alcoi",
      "alcoi (alcoy)": "Alcoi",
      "alcoy (alcoi)": "Alcoi",
  }
  clean_lower = name.strip().lower()
  if clean_lower in EXACT_FIXES:
    return EXACT_FIXES[clean_lower]

  LOWER_WORDS = {
      "de",
      "del",
      "d'",
      "l'",
      "la",
      "les",
      "el",
      "els",
      "los",
      "las",
      "a",
      "en",
      "i",
      "y",
  }
  words = name.strip().split()
  formatted_words = []
  for idx, word in enumerate(words):
    subparts = word.split("-")
    formatted_subparts = []
    for s_idx, sub in enumerate(subparts):
      sub_lower = sub.lower()
      if "'" in sub_lower:
        apo_parts = sub_lower.split("'")
        formatted_apo = [
            apo.capitalize() if a_idx > 0 else apo.lower()
            for a_idx, apo in enumerate(apo_parts)
        ]
        formatted_subparts.append("'".join(formatted_apo))
      elif sub_lower in LOWER_WORDS and idx > 0 and s_idx == 0:
        formatted_subparts.append(sub_lower)
      else:
        formatted_subparts.append(sub.capitalize())
    formatted_words.append("-".join(formatted_subparts))
  return " ".join(formatted_words)


def fix_gtfs_time_full(time_str):
  if not time_str:
    return ""
  parts = time_str.strip().split(":")
  if len(parts) == 3:
    try:
      hours = int(parts[0]) % 24
      return f"{hours:02d}:{parts[1]}:{parts[2]}"
    except ValueError:
      pass
  return time_str[:8]


def clean_coord(val):
  if not val:
    return 0.0
  val_str = str(val).strip().replace(",", ".")
  parts = val_str.split(".")
  if len(parts) > 2:
    val_str = parts[0] + "." + "".join(parts[1:])
  try:
    f = float(val_str)
    while f > 180 or f < -180:
      f /= 10.0
    return round(f, 6)
  except ValueError:
    return 0.0


def process_gtfs():
  # Obtener fecha y hora en zona horaria española
  now = datetime.now(SPAIN_TZ) if SPAIN_TZ else datetime.now()

  # LÓGICA DINÁMICA DE HORA:
  # Si es antes de las 23:00 -> HOY (T) y MAÑANA (T+1)
  # Si es a partir de las 23:00 -> MAÑANA (T+1) y PASADO MAÑANA (T+2)
  if now.hour < 23:
    day_start = now.date()
    day_end = day_start + timedelta(days=1)
    modo_desc = "Antes de las 23:00 -> Escaneando HOY y MAÑANA"
  else:
    day_start = now.date() + timedelta(days=1)
    day_end = day_start + timedelta(days=1)
    modo_desc = "A partir de las 23:00 -> Escaneando MAÑANA y PASADO MAÑANA"

  start_str = day_start.strftime("%Y%m%d")
  end_str = day_end.strftime("%Y%m%d")

  print(f"- Hora de ejecución detectada: {now.strftime('%Y-%m-%d %H:%M:%S')}")
  print(f"- {modo_desc}")
  print(f"- Rango seleccionado: [{start_str} - {end_str}]")

  download_and_extract_gtfs()

  # FILTRADO EXACTO DE SERVICIOS PARA CADA UNO DE LOS DOS DÍAS
  calendar_rows = []
  if os.path.exists("calendar.txt"):
    with open("calendar.txt", mode="r", encoding="utf-8-sig") as f:
      calendar_rows = list(clean_dict_reader(f))

  calendar_dates_rows = []
  if os.path.exists("calendar_dates.txt"):
    with open("calendar_dates.txt", mode="r", encoding="utf-8-sig") as f:
      calendar_dates_rows = list(clean_dict_reader(f))

  services_day_start = get_active_services_for_date(
      day_start, calendar_rows, calendar_dates_rows
  )
  services_day_end = get_active_services_for_date(
      day_end, calendar_rows, calendar_dates_rows
  )
  active_services = services_day_start | services_day_end

  print(f"  [OK] Servicios activos el {start_str}: {len(services_day_start)}")
  print(f"  [OK] Servicios activos el {end_str}: {len(services_day_end)}")
  print(
      f"  [OK] Total servicios únicos en vigor [{start_str}-{end_str}]:"
      f" {len(active_services)}"
  )

  # MAPEO DE PARADAS, LÍNEAS Y TRAYECTOS
  stops_dict = {}
  wheelchair_map = {}
  stops_txt_names = {}

  if os.path.exists("stops.txt"):
    with open("stops.txt", mode="r", encoding="utf-8-sig") as f:
      for row in clean_dict_reader(f):
        s_id = row.get("stop_id", "")
        raw_name = row.get("stop_name", "")
        if s_id:
          wheelchair_map[s_id] = row.get("wheelchair_boarding", "0") == "1"
          stops_txt_names[s_id] = format_station_name(raw_name)

  # 1. Cargar estaciones base de Valencia si existe el archivo CSV
  if os.path.exists("estaciones_cercanias_valencia.csv"):
    with open(
        "estaciones_cercanias_valencia.csv", mode="r", encoding="latin-1"
    ) as f:
      reader = csv.reader(f, delimiter=";")
      for r in reader:
        if r and (r[0].isdigit() or r[0].startswith("6")):
          s_id = r[0].strip()
          stops_dict[s_id] = {
              "stop_id": s_id,
              "nombre": (
                  format_station_name(r[1].strip())
                  if len(r) > 1
                  else f"Estación {s_id}"
              ),
              "lat": clean_coord(r[2]) if len(r) > 2 else 0.0,
              "lon": clean_coord(r[3]) if len(r) > 3 else 0.0,
              "wheelchair_accessible": wheelchair_map.get(s_id, False),
          }

  # 2. Cargar paradas de Vinaròs y del ramal de Alcoi directamente desde stops.txt
  if os.path.exists("stops.txt"):
    with open("stops.txt", mode="r", encoding="utf-8-sig") as f:
      for row in clean_dict_reader(f):
        s_id = row.get("stop_id", "")
        raw_name = row.get("stop_name", "")
        name_lower = raw_name.lower()

        is_vinaros = any(kw in name_lower for kw in VINAROS_STATION_KEYWORDS)
        is_alcoi = any(kw in name_lower for kw in ALCOI_STATION_KEYWORDS) or (
            s_id.isdigit() and 69001 <= int(s_id) <= 69011
        )

        if is_vinaros or is_alcoi:
          if s_id not in stops_dict:
            stops_dict[s_id] = {
                "stop_id": s_id,
                "nombre": format_station_name(raw_name),
                "lat": clean_coord(row.get("stop_lat", 0)),
                "lon": clean_coord(row.get("stop_lon", 0)),
                "wheelchair_accessible": wheelchair_map.get(s_id, False),
            }

  # MAPEO DE RUTAS
  route_map = {}
  if os.path.exists("routes.txt"):
    with open("routes.txt", mode="r", encoding="utf-8-sig") as f:
      for row in clean_dict_reader(f):
        r_id = row.get("route_id", "")
        r_short = row.get("route_short_name", "").upper().strip()
        r_long = row.get("route_long_name", "").upper().strip()

        if r_short in {"ER02", "ER-02", "C6", "C-6"}:
          route_map[r_id] = "C6"
        elif r_short in {
            "C1",
            "C2",
            "C3",
            "C4",
            "C5",
            "C-1",
            "C-2",
            "C-3",
            "C-4",
            "C-5",
        }:
          route_map[r_id] = r_short.replace("-", "")
        elif (
            "ALCOI" in r_short
            or "ALCOY" in r_short
            or "ALCOI" in r_long
            or "ALCOY" in r_long
            or r_short in {"ER01", "ER-01", "47", "R47", "R-47"}
        ):
          route_map[r_id] = "C2"

  # DETECCIÓN DINÁMICA DE TRAYECTOS (trips.txt)
  trips_info = {}
  if os.path.exists("trips.txt"):
    with open("trips.txt", mode="r", encoding="utf-8-sig") as f:
      for row in clean_dict_reader(f):
        r_id = row.get("route_id", "")
        headsign_upper = row.get("trip_headsign", "").upper()
        if r_id not in route_map and any(
            kw in headsign_upper for kw in ["ALCOI", "ALCOY"]
        ):
          route_map[r_id] = "C2"

    with open("trips.txt", mode="r", encoding="utf-8-sig") as f:
      for row in clean_dict_reader(f):
        t_id = row.get("trip_id", "")
        r_id = row.get("route_id", "")
        s_id = row.get("service_id", "")
        if r_id in route_map and s_id in active_services:
          trips_info[t_id] = {
              "linea": route_map[r_id],
              "destino": format_station_name(
                  row.get("trip_headsign", "").strip()
              ),
              "last_stop_id": None,
              "max_seq": -1,
          }

  # EXTRACCIÓN DE HORARIOS POR ESTACIÓN (stop_times.txt)
  station_arrivals = []
  if os.path.exists("stop_times.txt"):
    with open("stop_times.txt", mode="r", encoding="utf-8-sig") as f:
      for row in clean_dict_reader(f):
        s_id = row.get("stop_id", "")
        t_id = row.get("trip_id", "")
        if t_id in trips_info:
          seq = int(row.get("stop_sequence", 0) or 0)
          if seq > trips_info[t_id]["max_seq"]:
            trips_info[t_id]["max_seq"] = seq
            trips_info[t_id]["last_stop_id"] = s_id
          if s_id in stops_dict:
            arr_time = fix_gtfs_time_full(
                row.get("arrival_time") or row.get("departure_time", "")
            )
            if arr_time:
              station_arrivals.append((s_id, t_id, arr_time))

  # Resolver destinos vacíos utilizando la última parada del trayecto
  for t_id, meta in trips_info.items():
    if not meta["destino"] and meta["last_stop_id"]:
      last_id = meta["last_stop_id"]
      meta["destino"] = (
          stops_dict.get(last_id, {}).get("nombre")
          or stops_txt_names.get(last_id, "")
      )

  # Agrupar llegadas por estación
  station_horarios = {}
  for s_id, t_id, arr_time in station_arrivals:
    if s_id not in station_horarios:
      station_horarios[s_id] = {}
    meta = trips_info[t_id]
    key = (meta["linea"], meta["destino"] or "Destino no especificado", arr_time)
    if key not in station_horarios[s_id]:
      station_horarios[s_id][key] = []
    station_horarios[s_id][key].append(t_id)

  # Generar estructura JSON final
  final_output = []
  for s_id, s_data in stops_dict.items():
    if s_id in station_horarios:
      horarios_list = []
      lines_at_stop = set()
      for (linea, destino, llegada), trip_ids in station_horarios[s_id].items():
        lines_at_stop.add(linea)
        horarios_list.append({
            "linea": linea,
            "destino": destino,
            "llegada": llegada,
            "trip_ids": trip_ids,
        })
      horarios_list.sort(key=lambda x: x["llegada"])
      final_output.append({
          "stop_id": s_data["stop_id"],
          "nombre": s_data["nombre"],
          "lat": s_data["lat"],
          "lon": s_data["lon"],
          "wheelchair_accessible": s_data["wheelchair_accessible"],
          "lineas": sorted(list(lines_at_stop)),
          "horarios": horarios_list,
      })

  with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
    json.dump(final_output, f, ensure_ascii=False, indent=2)

  print(
      f"¡Proceso completado! Estaciones procesadas para el rango"
      f" [{start_str}-{end_str}]: {len(final_output)}"
  )


if __name__ == "__main__":
  process_gtfs()
