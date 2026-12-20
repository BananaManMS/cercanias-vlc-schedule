from collections import Counter
import csv
from datetime import datetime, timedelta
import io
import json
import os
import urllib.request
import zipfile

try:
  from zoneinfo import ZoneInfo

  SPAIN_TZ = ZoneInfo("Europe/Madrid")
except Exception:
  SPAIN_TZ = None

RENFE_GTFS_URL = (
    "https://ssl.renfe.com/ftransit/Fichero_CER_FOMENTO/fomento_transit.zip"
)
STATIONS_CSV = "estaciones_cercanias_valencia.csv"
OUTPUT_JSON = "cercanias_valencia_schedule_v2.json"

DAYS_AHEAD = 14

WEEKDAY_COLS = [
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
]

EXCLUDED_STOP_IDS = {"54514", "35203", "78607"}

IGNORED_HEADSIGNS = {"civis", "civi", "semidirecto", "semi directo"}

VINAROS_STOP_IDS = {
    "65318",  # Benicàssim
    "65304",  # Orpesa
    "65306",  # Torreblanca
    "65308",  # Alcalà de Xivert / Alcalá de Chivert
    "65311",  # Benicarló-Peníscola
    "65312",  # Vinaròs
}

VINAROS_STATION_KEYWORDS = [
    "benicàssim",
    "benicasim",
    "orpesa",
    "oropesa",
    "torreblanca",
    "alcalà de xivert",
    "alcala de xivert",
    "alcalá de chivert",
    "alcala de chivert",
    "xivert",
    "chivert",
    "benicarló",
    "benicarlo",
    "vinaròs",
    "vinaros",
]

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


def download_gtfs_bytes():
  print(f"- Descargando GTFS oficial desde {RENFE_GTFS_URL}...")
  req = urllib.request.Request(
      RENFE_GTFS_URL,
      headers={
          "User-Agent": (
              "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
          )
      },
  )
  with urllib.request.urlopen(req, timeout=90) as response:
    data = response.read()
  print(f"  [OK] Descargado ({len(data) / (1024 * 1024):.1f} MB).")
  return data


def iter_csv_from_zip(zf, filename):
  if filename not in zf.namelist():
    return
  with zf.open(filename, "r") as raw:
    text = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
    reader = csv.DictReader(text)
    if reader.fieldnames:
      reader.fieldnames = [f.strip() for f in reader.fieldnames]
    for row in reader:
      if row:
        yield {k.strip(): (v.strip() if v else "") for k, v in row.items() if k}


def read_stations_csv_rows(path):
  for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
    try:
      with open(path, mode="r", encoding=enc) as f:
        return list(csv.reader(f, delimiter=";"))
    except UnicodeDecodeError:
      continue
  return []


def format_station_name(name):
  if not name:
    return ""
  EXACT_FIXES = {
      "valencia nord": "València Nord",
      "valencia-nord": "València Nord",
      "valencia estacio del nord": "València Nord",
      "valencia-estacio del nord": "València Nord",
      "valència estació del nord": "València Nord",
      "valencia sant isidre": "València St. Isidre",
      "valencia-sant isidre": "València St. Isidre",
      "valència sant isidre": "València St. Isidre",
      "valencia cabanyal": "València-Cabanyal",
      "valencia-cabanyal": "València-Cabanyal",
      "valencia-la font de sant lluis": "València F. S. Lluís",
      "valència-la font de sant lluís": "València F. S. Lluís",
      "castello de la plana": "Castelló de la Plana",
      "castellon de la plana": "Castelló de la Plana",
      "castello": "Castelló de la Plana",
      "castellon": "Castelló de la Plana",
      "xativa": "Xàtiva",
      "l'alcudia": "L'Alcúdia de Crespins",
      "l'alcúdia": "L'Alcúdia de Crespins",
      "l'alcudia de crespins": "L'Alcúdia de Crespins",
      "l'enova-manuel": "L'Ènova-Manuel",
      "algemesi": "Algemesí",
      "benifaio": "Benifaió",
      "roca-cuper": "Roca-Cúper",
      "buñol": "Buñol",
      "bunol": "Buñol",
      "buãol": "Buñol",
      "buã‘ol": "Buñol",
      "puçol": "Puçol",
      "pucol": "Puçol",
      "puãol": "Puçol",
      "puã‡ol": "Puçol",
      "jerica-viver": "Jérica-Viver",
      "burriana-alquerias del niño perdido": "Burriana-Alquerías del Niño Perdido",
      "burriana-alquerias del nião perdido": "Burriana-Alquerías del Niño Perdido",
      "burriana-alquerias del niã‘o perdido": "Burriana-Alquerías del Niño Perdido",
      "burriana - alquerías del niño perdido": "Burriana-Alquerías del Niño Perdido",
      "estivella-albalat dels tarongers": "Estivella-Albalat dels Tarongers",
      "vinaros": "Vinaròs",
      "benicassim": "Benicàssim",
      "benicasim": "Benicàssim",
      "alcala de xivert": "Alcalà de Xivert",
      "alcalà de xivert": "Alcalà de Xivert",
      "alcala de chivert": "Alcalà de Xivert",
      "alcalá de chivert": "Alcalà de Xivert",
      "benicarlo-peniscola": "Benicarló-Peníscola",
      "benicarlo-peñiscola": "Benicarló-Peníscola",
      "benicarló-peñíscola": "Benicarló-Peníscola",
      "orpesa": "Orpesa",
      "oropesa": "Orpesa",
      "oropesa del mar": "Orpesa",
      "orpesa / oropesa del mar": "Orpesa",
      "xirivella-l'alter": "Xirivella-L'Alter",
      "xirivella-l alter": "Xirivella-L'Alter",
      "xirivella l'alter": "Xirivella-L'Alter",
      "alfafar-benetusser": "Alfafar-Benetússer",
      "alfafar-benetússer": "Alfafar-Benetússer",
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
      "dels",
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
            apo.capitalize()
            if a_idx > 0
            else (apo.capitalize() if idx == 0 and s_idx == 0 else apo.lower())
            for a_idx, apo in enumerate(apo_parts)
        ]
        formatted_subparts.append("'".join(formatted_apo))
      elif sub_lower in LOWER_WORDS and idx > 0 and s_idx == 0:
        formatted_subparts.append(sub_lower)
      else:
        formatted_subparts.append(sub.capitalize())
    formatted_words.append("-".join(formatted_subparts))
  return " ".join(formatted_words)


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


def parse_time_minutes(time_str):
  """Convierte 'HH:MM:SS' a minutos absolutos (24:05:00 -> 1445)."""
  if not time_str:
    return -1
  parts = time_str.strip().split(":")
  if len(parts) < 2:
    return -1
  try:
    return int(parts[0]) * 60 + int(parts[1])
  except ValueError:
    return -1


def normalize_valencia_line(route_id, route_short, route_long):
  """Devuelve C1..C6 o MD para rutas del núcleo 40 (València) y regionales Vinaròs/Alcoi."""
  r_id = route_id.upper().strip()
  r_short = route_short.upper().strip().replace(" ", "")
  r_long = route_long.upper().strip()

  is_valencia_nucleus = r_id.startswith("40")

  if is_valencia_nucleus:
    if r_short in {"ER02", "ER-02", "C6", "C-6"}:
      return "C6", True
    if r_short in {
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
      return r_short.replace("-", ""), True
    if (
        "ALCOI" in r_short
        or "ALCOY" in r_short
        or "ALCOI" in r_long
        or "ALCOY" in r_long
        or r_short in {"ER24", "ER-24", "ER01", "ER-01", "47", "R47", "R-47", "MD"}
    ):
      return "MD", True
    for code in ("C1", "C2", "C3", "C4", "C5", "C6"):
      if r_id.endswith(code):
        return code, True
    return None, False

  if r_short in {"ER02", "ER-02"}:
    return "C6", False
  if (
      r_short in {"ER24", "ER-24", "R47", "R-47"}
      or "ALCOI" in r_long
      or "ALCOY" in r_long
  ):
    return "MD", False

  return None, False


def get_active_services_for_date(
    target_date, calendar_rows, calendar_dates_rows
):
  date_str = target_date.strftime("%Y%m%d")
  weekday_col = WEEKDAY_COLS[target_date.weekday()]
  services = set()

  for row in calendar_rows:
    s_id = row.get("service_id", "")
    s_date = row.get("start_date", "")
    e_date = row.get("end_date", "") or s_date
    if s_id and s_date <= date_str <= e_date and row.get(weekday_col) == "1":
      services.add(s_id)

  for row in calendar_dates_rows:
    if row.get("date") == date_str:
      s_id = row.get("service_id", "")
      exc_type = row.get("exception_type", "")
      if exc_type == "1":
        services.add(s_id)
      elif exc_type == "2":
        services.discard(s_id)

  return services


def process_gtfs():
  now = datetime.now(SPAIN_TZ) if SPAIN_TZ else datetime.now()
  today = now.date()
  candidate_dates = [today + timedelta(days=i) for i in range(DAYS_AHEAD)]
  print(
      f"- Ejecutado: {now.strftime('%Y-%m-%d %H:%M:%S')} | Ventana:"
      f" {candidate_dates[0].strftime('%Y%m%d')} ->"
      f" {candidate_dates[-1].strftime('%Y%m%d')} ({DAYS_AHEAD} días)"
  )

  gtfs_bytes = download_gtfs_bytes()
  zf = zipfile.ZipFile(io.BytesIO(gtfs_bytes), "r")

  # 1. Leer calendarios y calcular servicios exactos por cada día
  calendar_rows = list(iter_csv_from_zip(zf, "calendar.txt"))
  calendar_dates_rows = list(iter_csv_from_zip(zf, "calendar_dates.txt"))

  service_to_days = {}
  date_strings = []
  active_dates_count = 0

  for d_idx, dt in enumerate(candidate_dates):
    d_str = dt.strftime("%Y%m%d")
    date_strings.append(d_str)
    svcs = get_active_services_for_date(dt, calendar_rows, calendar_dates_rows)
    if svcs:
      active_dates_count += 1
    for sid in svcs:
      service_to_days.setdefault(sid, []).append(d_idx)

  active_services = set(service_to_days.keys())
  print(
      f"  [OK] Días con calendario encontrado: {active_dates_count}/{DAYS_AHEAD}"
      f" ({len(active_services)} service_id activos en España)"
  )

  # 2. Catálogo de estaciones (CSV base + wheelchair y regionales desde stops.txt)
  stops_dict = {}
  wheelchair_map = {}
  all_stop_names = {}

  for row in iter_csv_from_zip(zf, "stops.txt"):
    s_id = row.get("stop_id", "")
    raw_name = row.get("stop_name", "")
    if not s_id:
      continue
    wheelchair_map[s_id] = 1 if row.get("wheelchair_boarding", "0") == "1" else 0
    all_stop_names[s_id] = format_station_name(raw_name)

  if os.path.exists(STATIONS_CSV):
    for r in read_stations_csv_rows(STATIONS_CSV):
      if r and r[0].strip().startswith("6"):
        s_id = r[0].strip()
        if s_id in EXCLUDED_STOP_IDS:
          continue
        stops_dict[s_id] = {
            "stop_id": s_id,
            "nombre": (
                format_station_name(r[1].strip())
                if len(r) > 1
                else f"Estación {s_id}"
            ),
            "lat": clean_coord(r[2]) if len(r) > 2 else 0.0,
            "lon": clean_coord(r[3]) if len(r) > 3 else 0.0,
            "wc": wheelchair_map.get(s_id, 0),
        }

  # Completar con paradas de Vinaròs (C6) y Alcoi (MD) desde stops.txt
  for row in iter_csv_from_zip(zf, "stops.txt"):
    s_id = row.get("stop_id", "")
    if (
        not s_id
        or not s_id.startswith("6")
        or s_id in EXCLUDED_STOP_IDS
        or s_id in stops_dict
    ):
      continue
    raw_name = row.get("stop_name", "")
    name_lower = raw_name.lower()
    is_vinaros = (s_id in VINAROS_STOP_IDS) or any(
        kw in name_lower for kw in VINAROS_STATION_KEYWORDS
    )
    is_alcoi = any(kw in name_lower for kw in ALCOI_STATION_KEYWORDS) or (
        s_id.isdigit() and 69001 <= int(s_id) <= 69011
    )
    if is_vinaros or is_alcoi:
      stops_dict[s_id] = {
          "stop_id": s_id,
          "nombre": format_station_name(raw_name),
          "lat": clean_coord(row.get("stop_lat", 0)),
          "lon": clean_coord(row.get("stop_lon", 0)),
          "wc": wheelchair_map.get(s_id, 0),
      }

  # 3. Filtrar rutas estrictamente a València (núcleo 40) + regionales explícitos
  route_map = {}
  for row in iter_csv_from_zip(zf, "routes.txt"):
    r_id = row.get("route_id", "")
    linea, is_strict = normalize_valencia_line(
        r_id, row.get("route_short_name", ""), row.get("route_long_name", "")
    )
    if linea:
      route_map[r_id] = (linea, is_strict)

  print(f"  [OK] Rutas de València seleccionadas: {len(route_map)}")

  # 4. Filtrar trips activos en nuestra ventana de días
  trips_meta = {}
  day_svc_counters = [Counter() for _ in range(DAYS_AHEAD)]

  for row in iter_csv_from_zip(zf, "trips.txt"):
    r_id = row.get("route_id", "")
    if r_id not in route_map:
      continue
    s_id = row.get("service_id", "")
    if s_id not in active_services:
      continue
    t_id = row.get("trip_id", "")
    if not t_id:
      continue

    linea, is_strict = route_map[r_id]
    wc_raw = row.get("wheelchair_accessible", "0")
    wc = 1 if wc_raw == "1" else (2 if wc_raw == "2" else 0)
    days = service_to_days[s_id]

    if is_strict and s_id.startswith("40"):
      for d_idx in days:
        day_svc_counters[d_idx][s_id] += 1

    raw_headsign = row.get("trip_headsign", "").strip()
    headsign = (
        ""
        if raw_headsign.lower() in IGNORED_HEADSIGNS
        else format_station_name(raw_headsign)
    )

    trips_meta[t_id] = {
        "linea": linea,
        "service_id": s_id,
        "days": days,
        "headsign": headsign,
        "wc": wc,
        "raw_stops": [],
    }

  print(f"  [OK] Circulaciones activas filtradas: {len(trips_meta)}")

  day_svc = [c.most_common(1)[0][0] if c else "" for c in day_svc_counters]

  valid_day_indices = [i for i in range(DAYS_AHEAD) if day_svc_counters[i]]
  if not valid_day_indices:
    raise RuntimeError(
        "No se encontraron servicios activos para València en el GTFS."
    )
  max_valid_day = max(valid_day_indices) + 1
  date_strings = date_strings[:max_valid_day]
  day_svc = day_svc[:max_valid_day]

  # 5. Leer stop_times.txt en streaming solo para nuestros trips de València
  for row in iter_csv_from_zip(zf, "stop_times.txt"):
    t_id = row.get("trip_id", "")
    meta = trips_meta.get(t_id)
    if meta is None:
      continue
    s_id = row.get("stop_id", "")
    if not s_id or s_id in EXCLUDED_STOP_IDS:
      continue
    try:
      seq = int(row.get("stop_sequence", 0) or 0)
    except ValueError:
      seq = 0
    arr_m = parse_time_minutes(row.get("arrival_time", ""))
    dep_m = parse_time_minutes(row.get("departure_time", ""))
    if arr_m < 0 and dep_m < 0:
      continue
    meta["raw_stops"].append((seq, s_id, arr_m, dep_m))

  # 6. Construir tablas compactas y deduplicar patrones entre días usando bitmask
  lines_set = set()
  dests_set = set()
  station_lines = {}
  resolved_trips = []

  for t_id, meta in trips_meta.items():
    raw_stops = meta["raw_stops"]
    if len(raw_stops) < 2:
      continue
    raw_stops.sort(key=lambda x: x[0])

    # Resolver destino final desde la última parada real (ignorando "Civis")
    last_stop_id = raw_stops[-1][1]
    dest_name = (
        meta["headsign"]
        or stops_dict.get(last_stop_id, {}).get("nombre")
        or all_stop_names.get(last_stop_id, "")
        or "Destino no especificado"
    )

    ordered_valencia_stops = []
    prev_m = -1
    last_idx = len(raw_stops) - 1
    for idx, (_, s_id, arr_m, dep_m) in enumerate(raw_stops):
      m = (
          (arr_m if arr_m >= 0 else dep_m)
          if idx == last_idx
          else (dep_m if dep_m >= 0 else arr_m)
      )
      if m < 0:
        continue
      if prev_m >= 0:
        while m < prev_m:
          m += 1440
      prev_m = m
      if s_id in stops_dict:
        ordered_valencia_stops.append((s_id, m))

    if len(ordered_valencia_stops) < 2:
      continue

    linea = meta["linea"]
    lines_set.add(linea)
    dests_set.add(dest_name)
    for s_id, _ in ordered_valencia_stops:
      station_lines.setdefault(s_id, set()).add(linea)

    resolved_trips.append((
        t_id,
        meta["days"],
        linea,
        dest_name,
        meta["wc"],
        ordered_valencia_stops,
    ))

  lines_list = sorted(lines_set)
  line_to_idx = {l: i for i, l in enumerate(lines_list)}

  dests_list = sorted(dests_set)
  dest_to_idx = {d: i for i, d in enumerate(dests_list)}

  sorted_stop_ids = sorted(stops_dict.keys())
  stop_to_idx = {sid: i for i, sid in enumerate(sorted_stop_ids)}

  stations_compact = []
  for sid in sorted_stop_ids:
    st = stops_dict[sid]
    line_indices = sorted(
        line_to_idx[l] for l in station_lines.get(sid, set()) if l in line_to_idx
    )
    stations_compact.append([
        sid,
        st["nombre"],
        st["lat"],
        st["lon"],
        st["wc"],
        line_indices,
    ])

  grouped_trips = {}
  for t_id, days, linea, dest_name, wc, val_stops in resolved_trips:
    l_idx = line_to_idx[linea]
    d_idx_dest = dest_to_idx[dest_name]
    stops_tuple = tuple((stop_to_idx[s_id], m) for s_id, m in val_stops)

    for day_i in days:
      if day_i >= max_valid_day:
        continue
      prefix = day_svc[day_i]
      if prefix and t_id.startswith(prefix):
        code = t_id[len(prefix) :]
      else:
        code = f"={t_id}"

      key = (l_idx, d_idx_dest, code, wc, stops_tuple)
      grouped_trips[key] = grouped_trips.get(key, 0) | (1 << day_i)

  trips_compact = []
  for (l_idx, d_idx_dest, code, wc, stops_tuple), mask in grouped_trips.items():
    trips_compact.append([
        mask,
        l_idx,
        d_idx_dest,
        code,
        wc,
        [[si, m] for si, m in stops_tuple],
    ])

  trips_compact.sort(key=lambda item: (item[5][0][1], item[1], item[3]))

  payload = {
      "v": 2,
      "generated_at": now.isoformat(timespec="seconds"),
      "dates": date_strings,
      "day_svc": day_svc,
      "lines": lines_list,
      "dests": dests_list,
      "stations": stations_compact,
      "trips": trips_compact,
  }

  with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

  size_kb = os.path.getsize(OUTPUT_JSON) / 1024.0
  print(
      f"¡Listo! {OUTPUT_JSON}: {len(date_strings)} días,"
      f" {len(stations_compact)} estaciones,"
      f" {len(trips_compact)} trenes únicos ({size_kb:.1f} KB)."
  )


if __name__ == "__main__":
  process_gtfs()
