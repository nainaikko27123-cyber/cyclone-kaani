"""Fetch the newest IMD national bulletin for Kaani, write data.json, push if changed."""
import io, json, re, subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from pypdf import PdfReader

ROOT = Path(__file__).parent
PAGE = "https://mausam.imd.gov.in/responsive/cycloneinformation.php"
IST = timezone(timedelta(hours=5, minutes=30))

def get(url):
    return subprocess.run(["/usr/bin/curl", "-fsSL", "--max-time", "60", "-A", "Mozilla/5.0", url],
                          check=True, capture_output=True).stdout

def main():
    if datetime.now(IST) > datetime(2026, 12, 15, tzinfo=IST):
        return  # storm is over
    links = re.findall(r"https://mausam\.imd\.gov\.in/backend/assets/cyclone_pdf/(\d+)__National_Bulletin_No_([\w.-]+\.pdf)",
                       get(PAGE).decode("utf-8", "replace"))
    if not links:
        return print("no bulletin link")
    num, rest = max(links, key=lambda x: int(x[0]))
    url = f"https://mausam.imd.gov.in/backend/assets/cyclone_pdf/{num}__National_Bulletin_No_{rest}"
    out = ROOT / "data.json"
    if out.exists() and json.loads(out.read_text())["url"] == url:
        return
    text = " ".join(p.extract_text() for p in PdfReader(io.BytesIO(get(url))).pages)
    text = re.sub(r"\s+", " ", text)
    if "Kaani" not in text:
        return print("not Kaani")
    track = []
    for d, mo, y, hm, lat, lon, w1, w2, gust, cat in re.findall(
            r"(\d\d)\.(\d\d)\.(\d\d) ?/ ?(\d{4}) ([\d.]+) ?/ ?([\d.]+) (\d+) ?- ?(\d+) gusting to (\d+) "
            r"((?:Extremely |Very )?(?:Severe )?Cyclonic Storm|Deep Depression|Depression|Well Marked Low Pressure Area)", text):
        t = datetime(2000 + int(y), int(mo), int(d), int(hm[:2]), int(hm[2:]), tzinfo=IST)
        track.append(dict(t=t.isoformat(), lat=float(lat), lon=float(lon), wind=f"{w1}-{w2}", gust=int(gust), cat=cat))
    if len(track) < 3 or not all(-10 < p["lat"] < 20 and 50 < p["lon"] < 90 for p in track):
        return print("could not read track, keeping old data:", url)
    m = re.search(r"(cross(?:ed)? (?:the )?Maldives .{0,300}?kmph(?: gusting to \d+ kmph)?)\.", text)
    out.write_text(json.dumps(dict(bulletin=num, url=url, issued=track_issue(text, track),
                                   crossing=m.group(1) if m else None, track=track), indent=1))
    for args in (["add", "data.json"], ["commit", "-m", f"IMD bulletin {num}"], ["push"]):
        subprocess.run(["git", "-C", str(ROOT), *args], check=True)

def track_issue(text, track):
    m = re.search(r"TIME OF ISSUE: ?(\d{4}) HOURS IST DATED: ?(\d\d)\.(\d\d)\.(\d{4})", text)
    if not m:
        return track[0]["t"]
    hm, d, mo, y = m.groups()
    return datetime(int(y), int(mo), int(d), int(hm[:2]), int(hm[2:]), tzinfo=IST).isoformat()

if __name__ == "__main__":
    main()
