#!/usr/bin/env python3
"""Horaire Celcat de la HE Vinci (groupe 1COS3) -> fichier iCal (.ics) pour un abonnement sur iPhone.

Non officiel : lit les mêmes données publiques que la page horaire.vinci.be.
Aucun identifiant n'est utilisé. Les noms d'enseignants ne sont pas recopiés.
"""
import hashlib
import html
import http.cookiejar
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = "https://horaire.vinci.be"
GROUP = "1COS3"
OUT = Path("1cos3.ics")
STATUS = Path("status.json")
TZ = ZoneInfo("Europe/Brussels")
DAYS_BACK, DAYS_AHEAD = 14, 120
ALARM_MIN = 10
UA = "Mozilla/5.0 (horaire-1cos3; abonnement personnel; 3 requetes par jour)"

ROOM_WORDS = re.compile(r"\b(salle|local|auditoire|aud|gym|gymnase|piscine|labo|laboratoire|hall|amphi|bâtiment|bat|terrain|dojo|studio)\b", re.I)
GROUP_LIKE = re.compile(r"^\d?[A-Z]{2,6}\d{0,3}[A-Z]?$")
MORE_GROUPS = re.compile(r"^\(\s*\d+\s+(more|autres?)\b", re.I)  # « (66 more...) » : suite tronquée de la liste des groupes
ROOM_CODE = re.compile(r"^[A-Z]{1,6}\d{1,3}[A-Z]?\b")  # code de bâtiment, ex. « MO84 119 »
TIME_LIKE = re.compile(r"^\d{1,2}[:h]\d{2}")


# ---------------------------------------------------------------- lecture Celcat
def fetch(start: str, end: str):
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    page = f"{BASE}/cal?vt=agendaWeek&et=group&fid0={GROUP}"
    try:  # certaines installations posent un cookie de session à l'ouverture de la page
        opener.open(urllib.request.Request(page, headers={"User-Agent": UA}), timeout=60).read()
    except Exception:
        pass
    data = urllib.parse.urlencode([
        ("start", start), ("end", end), ("resType", "103"), ("calView", "month"),
        ("federationIds[]", GROUP), ("colourScheme", "3"),
    ]).encode()
    req = urllib.request.Request(f"{BASE}/Home/GetCalendarData", data=data, headers={
        "User-Agent": UA,
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": page,
    })
    with opener.open(req, timeout=60) as r:
        body = r.read().decode("utf-8", "replace")
    return json.loads(body)


def desc_lines(desc):
    out = []
    for part in re.split(r"<br\s*/?>|\r?\n", desc or "", flags=re.I):
        t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", part))).strip()
        if t:
            out.append(t)
    return out


def as_list(v):
    if not v:
        return []
    if isinstance(v, str):
        return [v]
    return [str(x).strip() for x in v if x and str(x).strip()]


def module_title(line, modules):
    """« COSV1110-A-a [Mouvement et APS] » -> « Mouvement et APS » ; supprime la répétition « X ( X) »."""
    m = re.search(r"\[(.*)\]\s*$", line)
    t = (m.group(1) if m else line).strip()
    for code in modules:
        if t.startswith(code):
            t = t[len(code):].strip(" -:")
    rep = re.match(r"^(.*?)\s*\(\s*\1\s*\)$", t)
    if rep:
        t = rep.group(1).strip()
    return t or line


def classify(ev):
    """Répartit les lignes de la description. Les lignes « autres » (souvent des noms d'enseignants) ne sont jamais recopiées."""
    lines = desc_lines(ev.get("description"))
    modules = as_list(ev.get("modules"))
    sites = as_list(ev.get("sites"))
    cat = (ev.get("eventCategory") or "").strip()
    kinds, rooms, notes, title = [], [], [], ""
    for ln in lines:
        low = ln.lower()
        if modules and any(ln.startswith(m) for m in modules):
            kinds.append("module")
            title = title or module_title(ln, modules)
        elif cat and low == cat.lower():
            kinds.append("categorie")
        elif any(low == s_.lower() for s_ in sites):
            kinds.append("site")
        elif GROUP_LIKE.match(ln.replace(" ", "")) or MORE_GROUPS.match(ln):
            kinds.append("groupe")
        elif TIME_LIKE.match(ln):
            kinds.append("heure")
        elif ROOM_CODE.match(ln) or ROOM_WORDS.search(ln) or "[" in ln:
            kinds.append("salle")
            rooms.append(ln)
        elif re.search(r"\d", ln) and len(ln.split()) >= 2:
            kinds.append("precision")  # ex. « Tutorat séance 1 » : ajouté au titre
            notes.append(ln)
        else:
            kinds.append("autre")
    if not title and lines and kinds[0] == "autre" and len(lines[0].split()) >= 2:
        title = lines[0]  # activité sans code de cours (« Congé d'hiver », « EntreCOS Etudiant.es »)
    if not title:
        title = re.sub(r"^HE\s+", "", cat) if cat.startswith("HE ") else "Activité (horaire Vinci)"
    if notes and modules:
        title = f"{title} · {notes[0]}"
    cancelled = "annul" in " ".join([cat] + lines).lower()
    return {"title": title, "rooms": rooms, "sites": sites if not rooms else [], "cat": cat if not modules else "",
            "cancelled": cancelled, "kinds": kinds}


# ---------------------------------------------------------------- écriture iCal
def esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line: str) -> str:
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    out, cur = [], b""
    for ch in line:
        b = ch.encode("utf-8")
        if len(cur) + len(b) > (75 if not out else 74):
            out.append(cur.decode("utf-8"))
            cur = b""
        cur += b
    out.append(cur.decode("utf-8"))
    return "\r\n ".join(out)


def parse_dt(s: str):
    s = s.replace("Z", "")
    return datetime.fromisoformat(s[:19])


def utc(dt: datetime) -> str:
    return dt.replace(tzinfo=TZ).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def build_ics(events) -> str:
    L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//horaire-1cos3//Celcat Vinci//FR", "CALSCALE:GREGORIAN",
         "METHOD:PUBLISH", f"X-WR-CALNAME:Cours Vinci ({GROUP})", "X-WR-TIMEZONE:Europe/Brussels",
         "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H"]
    for ev in sorted(events, key=lambda e: (e.get("start") or "", str(e.get("id")))):
        if not ev.get("start"):
            continue
        info = classify(ev)
        uid_src = str(ev.get("id") or f"{ev.get('start')}-{info['title']}")
        uid = hashlib.sha1(uid_src.encode()).hexdigest()[:20] + "@horaire-1cos3"
        title = ("Annulé · " if info["cancelled"] else "") + info["title"]
        loc = " · ".join(info["rooms"] + info["sites"])
        desc = "\n".join([x for x in [info["cat"], f"Groupe {GROUP}", "Source : horaire.vinci.be"] if x])
        L += ["BEGIN:VEVENT", f"UID:{uid}", "DTSTAMP:20260101T000000Z"]
        start = parse_dt(ev["start"])
        end = parse_dt(ev["end"]) if ev.get("end") else start + timedelta(hours=1)
        if ev.get("allDay"):
            if end.date() <= start.date():
                end = start + timedelta(days=1)
            L += [f"DTSTART;VALUE=DATE:{start:%Y%m%d}", f"DTEND;VALUE=DATE:{end:%Y%m%d}"]
        else:
            L += [f"DTSTART:{utc(start)}", f"DTEND:{utc(end)}"]
        L.append(f"SUMMARY:{esc(title)}")
        if loc:
            L.append(f"LOCATION:{esc(loc)}")
        L.append(f"DESCRIPTION:{esc(desc)}")
        off = bool(re.search(r"cong[ée]|vacances|férié", info["title"], re.I)) or (end - start) >= timedelta(hours=8)
        if info["cancelled"]:
            L += ["STATUS:CANCELLED", "TRANSP:TRANSPARENT"]
        elif off:
            L.append("TRANSP:TRANSPARENT")  # congé ou journée entière : pas d'alerte
        elif not ev.get("allDay"):
            L += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{esc(info['title'])}",
                  f"TRIGGER:-PT{ALARM_MIN}M", "END:VALARM"]
        L.append("END:VEVENT")
    L.append("END:VCALENDAR")
    return "\r\n".join(fold(x) for x in L) + "\r\n"


def count_events(ics_text: str) -> int:
    return ics_text.count("BEGIN:VEVENT")


# ---------------------------------------------------------------- programme
def main(sample_file=None):
    today = date.today()
    start, end = (today - timedelta(days=DAYS_BACK)).isoformat(), (today + timedelta(days=DAYS_AHEAD)).isoformat()
    status = {"derniere_execution": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "groupe": GROUP, "periode": [start, end]}
    try:
        events = json.loads(Path(sample_file).read_text()) if sample_file else fetch(start, end)
        if not isinstance(events, list):
            raise ValueError(f"réponse inattendue ({type(events).__name__})")
    except Exception as exc:  # on garde le fichier précédent
        status.update(ok=False, message=f"Lecture impossible : {type(exc).__name__}: {str(exc)[:200]}")
        STATUS.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n")
        print(status["message"])
        return 0
    ics = build_ics(events)
    n = count_events(ics)
    previous = count_events(OUT.read_text()) if OUT.exists() else 0
    if n == 0 and previous > 0:
        status.update(ok=False, evenements=0, message="0 cours reçu : fichier précédent conservé (vacances ou site indisponible)")
    else:
        OUT.write_text(ics)
        status.update(ok=True, evenements=n, message="Fichier à jour")
    # structure seulement (aucun contenu) pour pouvoir ajuster la lecture si besoin
    if events:
        status["champs_celcat"] = sorted(events[0].keys())
        status["structure_description"] = [classify(e)["kinds"] for e in events[:3]]
    STATUS.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n")
    print(status["message"], n)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else None))
