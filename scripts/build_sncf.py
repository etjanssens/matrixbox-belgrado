"""Zet de dienstregeling van SNCF (TGV INOUI, OUIGO, Intercités, TER, ICE, Lyria) om naar JSON per station.

Bron: "Réseau SNCF TGV, Intercités et TER" op transport.data.gouv.fr, één GTFS voor heel Frankrijk
(licentie ODbL: naamsvermelding SNCF, afgeleide data onder dezelfde licentie).

SNCF geeft elk station een StopArea ("StopArea:OCE87391003") met daaronder een StopPoint per product
("StopPoint:OCETGV INOUI-87391003", "StopPoint:OCETrain TER-87391003", …). De server van T-Skylt kiest er
maar één van, waardoor bv. in Paris Montparnasse alle TGV's ontbreken. Hier voegen we alles per StopArea
samen; het station-ID op de MatrixBox is de UIC-code (87391003).

Het product (TGV, OUIGO, …) staat alleen in dat StopPoint-ID, niet in routes.txt; voor TER tonen we de
lijncode uit route_short_name (K61, C50). Net als bij Renfe rekenen we de ritten uit voor gisteren t/m
DAYS_AHEAD dagen vooruit; de Worker legt er de live vertragingen (GTFS-RT) overheen. Daarvoor bewaren we per
rit de sleutel "OCESN<treinnummer>F": zo heet dezelfde rit in de live feed (die kortere trip_id's heeft).

Uitvoer (standaard ./public/sncf), zelfde vorm als Renfe:
  stops.json          [[uic, uic, naam, richting-hint], ...]
  dep/<uic>.json      {"l": [[lijn, modus, bestemming, 0, kleur], ...],
                       "d": {"YYYYMMDD": [[minuten, lijn-index, rit-sleutel], ...], ...}}

Gebruik:
  python3 scripts/build_sncf.py                     # downloadt de GTFS
  python3 scripts/build_sncf.py --zip sncf.zip public/sncf
"""
import argparse
import datetime
import io
import json
import os
import re
import shutil
import urllib.request
import zipfile
from collections import Counter, defaultdict
from zoneinfo import ZoneInfo

from build_renfe import active_dates, read_csv, to_minutes

URL = "https://eu.ftp.opendatasoft.com/sncf/plandata/Export_OpenData_SNCF_GTFS_NewTripId.zip"
DAYS_AHEAD = 4

# Product (uit het StopPoint-ID) -> (lijnaanduiding, modus, kleur). None als lijn = TER-lijncode uit routes.txt.
# Kleuren zijn eigen keuzes in de stijl van de merken; TER gebruikt route_color uit de GTFS.
PRODUCTS = {
    "TGV INOUI": ("TGV", "TRAIN", "9B2743"),
    "OUIGO": ("OUI", "TRAIN", "E5007D"),
    "INTERCITES": ("IC", "TRAIN", "2E3F8F"),
    "INTERCITES de nuit": ("ICN", "TRAIN", "1E2A5A"),
    "ICE": ("ICE", "TRAIN", "E2001A"),
    "Lyria": ("LYR", "TRAIN", "C4122F"),
    "Train TER": (None, "TRAIN", ""),
    "TramTrain": (None, "TRAM", ""),
    "Train": (None, "TRAIN", ""),
    "Car TER": (None, "BUS", "888888"),
    "Car à réservation": (None, "BUS", "888888"),
    "Navette": (None, "BUS", "888888"),
}

TRIP_KEY = re.compile(r"^(OCESN\d+F)")
UIC = re.compile(r"(\d{8})$")


def product(stop_id):
    # "StopPoint:OCETGV INOUI-87391003" -> "TGV INOUI"
    return stop_id.split(":", 1)[-1][3:].rsplit("-", 1)[0]


def short_station(name):
    # Bestemming op het bord: "Paris Gare de Lyon Hall 1 - 2" -> "Paris Gare de Lyon"
    return re.sub(r"\s+Hall\s+\d.*$", "", name)


def build(zf, out):
    today = datetime.datetime.now(ZoneInfo("Europe/Paris")).date()
    window = [today + datetime.timedelta(days=i) for i in range(-1, DAYS_AHEAD + 1)]

    names = {}
    for s in read_csv(zf, "stops.txt"):
        m = UIC.search(s["stop_id"])
        if m and s.get("location_type") == "1":
            names[m.group(1)] = s["stop_name"]
    for s in read_csv(zf, "stops.txt"):  # StopPoints zonder StopArea (komt zelden voor)
        m = UIC.search(s["stop_id"])
        if m:
            names.setdefault(m.group(1), s["stop_name"])

    routes = {r["route_id"]: r for r in read_csv(zf, "routes.txt")}
    dates = active_dates(zf, window)
    trips = {}
    for t in read_csv(zf, "trips.txt"):
        if dates.get(t["service_id"]):
            key = TRIP_KEY.match(t["trip_id"])
            trips[t["trip_id"]] = (routes[t["route_id"]], key.group(1) if key else "", dates[t["service_id"]])

    stop_times = defaultdict(list)
    for st in read_csv(zf, "stop_times.txt"):
        if st["trip_id"] in trips:
            stop_times[st["trip_id"]].append(
                (int(st["stop_sequence"]), st["stop_id"], st["departure_time"], st.get("pickup_type", "0")))
    print(len(trips), "ritten in venster,", len(stop_times), "met haltetijden")

    per_stop = defaultdict(lambda: defaultdict(set))  # uic -> datum -> {(minuten, lijninfo, rit-sleutel)}
    unknown = Counter()
    for trip_id, stops in stop_times.items():
        route, key, trip_dates = trips[trip_id]
        stops.sort()
        last = UIC.search(stops[-1][1])
        dest = short_station(names.get(last.group(1), "")) if last else ""
        prod = product(stops[0][1])
        if prod not in PRODUCTS:
            unknown[prod] += 1
        line, mode, color = PRODUCTS.get(prod, (None, "BUS" if route["route_type"] == "3" else "TRAIN", ""))
        if line is None:
            line = route["route_short_name"]
            # Product "Train" zonder type (Paris-Rennes/Nantes/Bordeaux/Bruxelles) heeft TGV-asnummers als
            # lijnnaam ("734A"): voor reizigers betekenisloos, dus een neutrale "TRN"
            if re.fullmatch(r"\d{3}[A-Z]", line):
                line = "TRN"
            elif not line or len(line) > 4:
                line = "BUS" if mode == "BUS" else "TER"
            color = color or route.get("route_color", "")
        info = (line, mode, dest, 0, color)
        for _, stop_id, dep, pickup in stops[:-1]:  # op de eindhalte vertrekt niets
            if pickup == "1":
                continue
            m = UIC.search(stop_id)
            if not m:
                continue
            minutes = to_minutes(dep)
            for d in trip_dates:
                per_stop[m.group(1)][d].add((minutes, info, key))
    if unknown:
        print("onbekende producten (standaard gebruikt):", dict(unknown))

    dep_dir = os.path.join(out, "dep")
    os.makedirs(dep_dir, exist_ok=True)
    stops_out = []
    for uic, by_date in per_stop.items():
        lines, index, data = [], {}, {}
        dest_count = Counter()
        for d, deps in by_date.items():
            rows = []
            for minutes, info, key in sorted(deps):
                if info not in index:
                    index[info] = len(lines)
                    lines.append(list(info))
                rows.append([minutes, index[info], key])
                dest_count[info[2]] += 1
            data[d] = rows
        with open(os.path.join(dep_dir, uic + ".json"), "w", encoding="utf-8") as f:
            json.dump({"l": lines, "d": data}, f, ensure_ascii=False, separators=(",", ":"))
        hint = ", ".join(h for h, _ in dest_count.most_common(2))
        stops_out.append([uic, uic, names.get(uic, uic), hint])

    stops_out.sort(key=lambda s: s[2])
    with open(os.path.join(out, "stops.json"), "w", encoding="utf-8") as f:
        json.dump(stops_out, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(out, "info.json"), "w", encoding="utf-8") as f:
        json.dump({"built": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                   "window": [window[0].isoformat(), window[-1].isoformat()],
                   "source": "SNCF, Réseau SNCF TGV, Intercités et TER (transport.data.gouv.fr)",
                   "license": "ODbL"}, f, ensure_ascii=False)
    print(f"{len(stops_out)} stations geschreven naar {out}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--zip", help="lokaal GTFS-zipbestand")
    parser.add_argument("out", nargs="?", default="public/sncf")
    args = parser.parse_args()

    if args.zip:
        raw = open(args.zip, "rb").read()
    else:
        print("download", URL)
        with urllib.request.urlopen(URL, timeout=600) as r:
            raw = r.read()

    if os.path.isdir(args.out):
        shutil.rmtree(args.out)
    os.makedirs(args.out)
    build(zipfile.ZipFile(io.BytesIO(raw)), args.out)


if __name__ == "__main__":
    main()
