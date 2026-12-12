#!/usr/bin/env python3
"""Fetch embedded / IoT / edge-AI job offers for the dashboard and write jobs.json.

Runs daily in GitHub Actions (see .github/workflows/refresh.yml). Standard library only.
Every source is optional: a source that fails is logged in jobs.json["sources"] and skipped.
"""
import hashlib, html, json, re, sys, time, urllib.request
from datetime import datetime, timezone

UA = "Mozilla/5.0 (job-dashboard; +https://github.com)"
MAX_AGE_DAYS = 45

# ---- Scoring ---------------------------------------------------------------
# (pattern, weight, category, skill label shown on the dashboard) - from the CV and PFE
SIGNALS = [
    (r"\bembedded|embarqu", 22, "fw", "Embarqué"), (r"\bfirmware|micrologiciel", 22, "fw", "Firmware"),
    (r"\bstm32|\bcortex-?m", 14, "fw", "STM32"), (r"\bfreertos|\brtos\b|zephyr", 14, "fw", "FreeRTOS"),
    (r"microcontr|\bmcu\b", 12, "fw", "Microcontrôleurs"), (r"\bc/c\+\+|\bc\+\+|\bembedded c\b", 8, "fw", "C/C++"),
    (r"\bble\b|bluetooth|\bmesh\b", 16, "iot", "BLE Mesh"), (r"\biot\b|internet of things|objets connectés", 16, "iot", "IoT"),
    (r"\besp32|\bnrf5|\bzigbee|\blora", 12, "iot", "ESP32"), (r"\bmqtt", 8, "iot", "MQTT"),
    (r"\bsensor|capteur|\bimu\b", 6, "iot", "Capteurs"), (r"influxdb|grafana|docker", 4, "iot", "Docker/Grafana"),
    (r"raspberry|embedded linux|linux embarqué|yocto|buildroot", 12, "fw", "Linux embarqué"),
    (r"computer vision|vision par ordinateur|opencv|\byolo", 14, "cv", "Vision/OpenCV"),
    (r"edge ai|tinyml|on-device|machine learning core", 14, "cv", "Edge AI"), (r"\bpython\b", 4, "cv", "Python"),
    (r"\bfpga|\bvhdl|verilog", 14, "hw", "FPGA/VHDL"), (r"\bpcb\b|altium|hardware design|électronique", 10, "hw", "PCB/Altium"),
    (r"\bflutter|firebase", 4, None, "Flutter"),
    (r"\bjunior|graduate|entry|débutant|jeune diplômé|new grad|\bintern|stage|alternance", 10, None, None),
]
PENALTIES = [
    (r"\bsenior|\bsr\.?\b|\blead\b|principal|\bstaff\b|head of|manager|director", -28),
    (r"\b(5|6|7|8|10)\+? ?(years|ans)", -18),
    (r"security clearance|us citizen|clearance required|itar", -40),
    (r"sales|account executive|recruiter|marketing", -40),
]
STRONG = re.compile(r"embedded|embarqu|firmware|stm32|rtos|microcontr|\bmcu\b|\bble\b|bluetooth|\biot\b|esp32|"
                    r"fpga|vhdl|verilog|embedded linux|computer vision|opencv|edge ai|tinyml|\bpcb\b", re.I)

def score(title, desc):
    text = f"{title} {title} {desc}"  # title counts double
    s, cats, skills = 20, {}, []
    for pat, w, cat, label in SIGNALS:
        if re.search(pat, text, re.I):
            s += w
            if cat: cats[cat] = cats.get(cat, 0) + w
            if label: skills.append(label)
    for pat, w in PENALTIES:
        if re.search(pat, title, re.I): s += w
    s = max(0, min(100, s))
    cat = max(cats, key=cats.get) if cats else "fw"
    return s, cat, skills

def region(loc):
    l = (loc or "").lower()
    if re.search(r"tunis|sfax|sousse|tunisie|tunisia|ariana|nabeul|bizerte", l): return "tn"
    if re.search(r"france|paris|lyon|toulouse|grenoble|nantes|sophia|marseille|lille|rennes", l): return "fr"
    # Outside Europe (checked before "remote": "Remote - USA" is not open from Tunisia either)
    if re.search(r"\bus\b|\busa\b|united states|\bamericas?\b|canada|brazil|mexico|latam|india|singapore|australia|"
                 r"japan|china|israel|california|, ca\b|texas|, tx\b|washington|seattle|new york|massachusetts|boston|"
                 r"colorado|virginia|florida|arizona|utah|oregon|illinois|michigan|ohio|pennsylvania|carolina", l):
        return "world"
    if re.search(r"remote|anywhere|worldwide|télétravail", l) or not l: return "remote"
    return "eu"

def clean(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8", "replace"))

def iso(ts):
    """Accept epoch seconds, epoch ms (Lever) or ISO strings."""
    if ts is None or ts == "": return None
    if isinstance(ts, (int, float)) or str(ts).isdigit():
        t = float(ts)
        if t > 1e11: t /= 1000  # milliseconds
        return datetime.fromtimestamp(t, timezone.utc).date().isoformat()
    return str(ts)[:10]

# ---- Sources ---------------------------------------------------------------
def remotive():
    out = []
    for q in ("embedded", "firmware", "iot", "fpga"):
        for j in get(f"https://remotive.com/api/remote-jobs?search={q}&limit=60").get("jobs", []):
            out.append(dict(title=j["title"], company=j["company_name"], location=j.get("candidate_required_location") or "Remote",
                            url=j["url"], posted=iso(j.get("publication_date")), desc=clean(j.get("description"))[:3000]))
        time.sleep(1)
    return out

def arbeitnow():
    out = []
    for page in (1, 2, 3, 4):
        for j in get(f"https://www.arbeitnow.com/api/job-board-api?page={page}").get("data", []):
            out.append(dict(title=j["title"], company=j["company_name"], location=j.get("location") or "",
                            url=j["url"], posted=iso(j.get("created_at")), desc=clean(j.get("description"))[:3000]
                            + " " + " ".join(j.get("tags", []))))
        time.sleep(1)
    return out

def remoteok():
    out = []
    for j in get("https://remoteok.com/api")[1:]:
        out.append(dict(title=j.get("position", ""), company=j.get("company", ""), location=j.get("location") or "Remote",
                        url=j.get("url", ""), posted=iso(j.get("epoch")), desc=clean(j.get("description"))[:3000]
                        + " " + " ".join(j.get("tags", []))))
    return out

def jobicy():
    out = []
    for tag in ("embedded", "firmware", "iot"):
        for j in get(f"https://jobicy.com/api/v2/remote-jobs?count=50&tag={tag}").get("jobs", []):
            out.append(dict(title=j["jobTitle"], company=j["companyName"], location=j.get("jobGeo") or "Remote",
                            url=j["url"], posted=iso(j.get("pubDate")), desc=clean(j.get("jobDescription"))[:3000]))
        time.sleep(1)
    return out

# Company career boards. Slugs are not predictable: check each one at
# https://boards-api.greenhouse.io/v1/boards/<slug>/jobs or https://api.lever.co/v0/postings/<slug>
# A wrong slug only shows up as an error in jobs.json["sources"].
GREENHOUSE = ["samsara", "andurilindustries", "skydio", "flyzipline", "wiliot"]
LEVER = ["zoox", "tile"]

def greenhouse(slug):
    d = get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
    return [dict(title=j["title"], company=slug.capitalize(), location=(j.get("location") or {}).get("name", ""),
                 url=j["absolute_url"], posted=iso(j.get("updated_at")), desc="") for j in d.get("jobs", [])]

def lever(slug):
    return [dict(title=j["text"], company=slug.capitalize(), location=(j.get("categories") or {}).get("location", ""),
                 url=j["hostedUrl"], posted=iso(j.get("createdAt")), desc=clean(j.get("descriptionPlain"))[:3000])
            for j in get(f"https://api.lever.co/v0/postings/{slug}?mode=json")]

def main():
    sources = {"Remotive": remotive, "Arbeitnow": arbeitnow, "Remote OK": remoteok, "Jobicy": jobicy}
    sources.update({f"Greenhouse · {s}": (lambda s=s: greenhouse(s)) for s in GREENHOUSE})
    sources.update({f"Lever · {s}": (lambda s=s: lever(s)) for s in LEVER})
    report, jobs, seen = {}, [], set()
    today = datetime.now(timezone.utc).date()
    for name, fn in sources.items():
        try:
            raw = fn()
        except Exception as e:  # keep going: one dead source must not empty the page
            report[name] = f"erreur: {type(e).__name__}"
            print(f"[{name}] {e}", file=sys.stderr)
            continue
        kept = 0
        for j in raw:
            if not STRONG.search(f"{j['title']} {j['desc']}"): continue
            key = (j["title"].lower().strip(), j["company"].lower().strip())
            if key in seen or not j["url"]: continue
            if j["posted"]:
                try:
                    if (today - datetime.fromisoformat(j["posted"]).date()).days > MAX_AGE_DAYS: continue
                except ValueError:
                    pass
            s, cat, skills = score(j["title"], j["desc"])
            if s < 25: continue
            seen.add(key); kept += 1
            jobs.append(dict(id=hashlib.md5(j["url"].encode()).hexdigest()[:10], title=j["title"], company=j["company"],
                             location=j["location"] or "Remote", region=region(j["location"]), url=j["url"],
                             source=name, posted=j["posted"], score=s, cat=cat, skills=skills[:6]))
        report[name] = kept
    jobs.sort(key=lambda j: (-j["score"], j["posted"] or ""))
    out = {"updated": datetime.now(timezone.utc).isoformat(timespec="minutes"), "sample": False,
           "sources": report, "jobs": jobs[:300]}
    with open("jobs.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"{len(jobs)} offres retenues", report)

if __name__ == "__main__":
    main()
