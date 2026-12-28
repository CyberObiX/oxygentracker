"""Web UI for OxygenTracker (standard library only).

Run:
    python app.py            # serves on http://127.0.0.1:8023
    python app.py --port 8080

Everything runs locally; nothing you enter is sent anywhere. All
facility data is fictional DEMO data — this tool does not query any
real hospital, gas supplier or refill service, and a result here
cannot confirm a real cylinder or refill. In a real emergency, phone
the facility first.
"""

from __future__ import annotations

import argparse
import html
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from checker import (
    CYLINDER_SIZE_LABELS,
    CYLINDER_SIZES,
    URGENCY_LABELS,
    URGENCY_LEVELS,
    get_facility,
    search_facilities,
)

FORM_HTML = """<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>OxygenTracker — oxygen cylinder search (DEMO)</title>
<style>
body {{ font-family: sans-serif; max-width: 760px; margin: 2em auto; padding: 0 1em; }}
label {{ display: block; margin-top: 1em; font-weight: bold; }}
input[type=text], select {{ width: 100%; padding: 0.5em; margin-top: 0.25em; }}
button {{ margin-top: 1em; padding: 0.6em 1.2em; font-size: 1em; }}
li {{ margin-bottom: 0.5em; }}
.demo {{ background: #fff3cd; border: 1px solid #e6c200; padding: 0.75em; }}
.verdict {{ font-weight: bold; }}
.available {{ color: #1a7f37; }}
.low {{ color: #9a6700; }}
.refill {{ color: #0b5cad; }}
.empty {{ color: #b3261e; }}
table {{ border-collapse: collapse; width: 100%; margin-top: 1em; }}
th, td {{ border-collapse: collapse; border: 1px solid #ccc; padding: 0.4em 0.6em; text-align: left; }}
</style></head>
<body>
<h1>OxygenTracker</h1>
<p>Find which facility has an oxygen cylinder of the size you need,
or can refill an empty one, before you set off. Pick the cylinder
size, the area, how far you can travel, and how urgent it is.
Everything runs on this computer — nothing you enter leaves it.</p>
<p class="demo"><b>DEMO DATA WARNING:</b> every facility listed here
is fictional and every cylinder count is made up, for demonstration
only. There is no live oxygen data source behind this tool. It
<b>cannot</b> confirm a real cylinder or refill — in a real
emergency, always phone the facility first.</p>
<form method="post" action="/">
  <label>Cylinder size needed
    <select name="size">
      {size_options}
    </select></label>
  <label>Area or town (leave blank to search all areas)
    <input type="text" name="area" value="{area}"></label>
  <label>Maximum distance in km
    <input type="text" name="distance" value="{distance}"></label>
  <label>How urgent is it?
    <select name="urgency">
      {urgency_options}
    </select></label>
  <button type="submit">Search for oxygen</button>
</form>
{result}
</body></html>
"""

RESULT_HTML = """<hr>
<h2>Results — {label} {area}within {distance:g} km, {urgency}</h2>
<p>{summary}</p>
<table>
<tr><th>Facility (DEMO)</th><th>Area</th><th>Distance</th>
<th>In stock</th><th>Refill</th><th>Last updated</th><th>Verdict</th></tr>
{rows}
</table>
<p>Click a facility name for its full details.</p>
<h2>What to do</h2>
<ul>{advice}</ul>
"""

ROW_HTML = """<tr><td><a href="/facility?name={name_q}">{name}</a></td>
<td>{area}</td><td>{distance:g} km</td>
<td>{stock}</td><td>{refill}</td><td>{updated}</td>
<td class="verdict {css}">{verdict}</td></tr>
"""

DETAIL_HTML = """<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>{name} — OxygenTracker (DEMO)</title>
<style>
body {{ font-family: sans-serif; max-width: 760px; margin: 2em auto; padding: 0 1em; }}
.demo {{ background: #fff3cd; border: 1px solid #e6c200; padding: 0.75em; }}
table {{ border-collapse: collapse; width: 100%; margin-top: 1em; }}
th, td {{ border: 1px solid #ccc; padding: 0.4em 0.6em; text-align: left; }}
</style></head>
<body>
<p><a href="/">← Back to search</a></p>
<h1>{name}</h1>
<p class="demo"><b>DEMO DATA WARNING:</b> this facility is fictional
and every figure below is made up, for demonstration only. It
<b>cannot</b> confirm a real cylinder or refill — in a real
emergency, always phone the facility first.</p>
<table>
<tr><th>Area</th><td>{area}</td></tr>
<tr><th>Distance</th><td>{distance:g} km</td></tr>
<tr><th>Small cylinders (5 L) in stock</th><td>{small}</td></tr>
<tr><th>Medium cylinders (10 L) in stock</th><td>{medium}</td></tr>
<tr><th>Large cylinders (40 L) in stock</th><td>{large}</td></tr>
<tr><th>Refill service</th><td>{refill}</td></tr>
<tr><th>Contact (DEMO)</th><td>{contact}</td></tr>
<tr><th>Last updated</th><td>{updated}</td></tr>
</table>
<p>{refill_note}</p>
</body></html>
"""

NOT_FOUND_HTML = """<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>Not found — OxygenTracker (DEMO)</title>
<style>body {{ font-family: sans-serif; max-width: 760px; margin: 2em auto; padding: 0 1em; }}</style></head>
<body>
<p><a href="/">← Back to search</a></p>
<h1>Facility not found</h1>
<p>No DEMO facility matches {name}. The demo list has eight
fictional facilities — go back and search again.</p>
</body></html>
"""

VERDICT_CSS = {
    "AVAILABLE": "available",
    "LOW": "low",
    "REFILL AVAILABLE": "refill",
    "EMPTY": "empty",
}


def _render_result(result) -> str:
    label = CYLINDER_SIZE_LABELS[result.cylinder_size]
    area = f"in {result.area}, " if result.area else ""
    urgency = URGENCY_LABELS[result.urgency].split(" — ")[0].lower()
    if not result.results:
        summary = ("No DEMO facility matches that search. Try a "
                   "larger maximum distance or another area.")
    else:
        summary = (
            f"{len(result.usable)} of {len(result.results)} "
            f"facility(ies) in range can help for this urgency; "
            f"{result.empty_in_range} in range are empty; "
            f"{result.excluded_out_of_range} DEMO facility(ies) are "
            f"beyond the distance limit; "
            f"{result.excluded_other_area} in other areas."
        )
    rows = "".join(
        ROW_HTML.format(
            name_q=urllib.parse.quote_plus(item.facility.name),
            name=html.escape(item.facility.name),
            area=html.escape(item.facility.area),
            distance=item.facility.distance_km,
            stock=item.cylinders_available,
            refill="Yes" if item.facility.refill_available else "No",
            updated=html.escape(item.facility.last_updated),
            verdict=html.escape(item.verdict),
            css=VERDICT_CSS[item.verdict],
        )
        for item in result.results
    )
    advice = "".join(
        f"<li>{html.escape(a)}</li>" for a in result.advice
    )
    return RESULT_HTML.format(
        label=html.escape(label),
        area=html.escape(area),
        distance=result.max_distance_km,
        urgency=html.escape(urgency),
        summary=html.escape(summary),
        rows=rows,
        advice=advice,
    )


def _render_detail(facility) -> str:
    if facility.refill_available:
        refill_note = ("This facility can refill an empty cylinder on "
                       "site — bring your own empty cylinder.")
    else:
        refill_note = ("This facility offers no refill service — it "
                       "can only help if it has a cylinder in stock.")
    return DETAIL_HTML.format(
        name=html.escape(facility.name),
        area=html.escape(facility.area),
        distance=facility.distance_km,
        small=facility.small_cylinders,
        medium=facility.medium_cylinders,
        large=facility.large_cylinders,
        refill="Yes" if facility.refill_available else "No",
        contact=html.escape(facility.contact),
        updated=html.escape(facility.last_updated),
        refill_note=html.escape(refill_note),
    )


def _select_options(items, labels, selected) -> str:
    rows = []
    for key in items:
        sel = "selected" if key == selected else ""
        rows.append(
            f'<option value="{key}" {sel}>'
            f"{html.escape(labels[key])}</option>"
        )
    return "\n".join(rows)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep the console quiet
        pass

    def _send(self, body: str, status: int = 200) -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _page(self, size="large", area="", distance="50",
              urgency="critical", result="") -> str:
        return FORM_HTML.format(
            size_options=_select_options(
                CYLINDER_SIZES, CYLINDER_SIZE_LABELS, size),
            area=html.escape(area),
            distance=html.escape(distance),
            urgency_options=_select_options(
                URGENCY_LEVELS, URGENCY_LABELS, urgency),
            result=result,
        )

    def do_GET(self) -> None:  # noqa: N802 - http.server naming
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/facility":
            query = urllib.parse.parse_qs(parsed.query)
            name = query.get("name", [""])[0]
            facility = get_facility(name)
            if facility is None:
                self._send(
                    NOT_FOUND_HTML.format(name=html.escape(name)),
                    status=404,
                )
            else:
                self._send(_render_detail(facility))
            return
        self._send(self._page())

    def do_POST(self) -> None:  # noqa: N802 - http.server naming
        length = int(self.headers.get("Content-Length", 0))
        fields = urllib.parse.parse_qs(
            self.rfile.read(length).decode("utf-8", "replace"))

        def get(name: str) -> str:
            return fields.get(name, [""])[0].strip()

        size = get("size") or "small"
        area = get("area")
        distance_text = get("distance") or "50"
        urgency = get("urgency") or "routine"
        try:
            distance = float(distance_text)
            result = search_facilities(size, area, distance,
                                       urgency=urgency)
            rendered = _render_result(result)
        except ValueError as exc:
            rendered = (
                "<hr><p><b>Error:</b> "
                f"{html.escape(str(exc))}</p>"
                "<p>Check the size, area, distance and urgency and "
                "try again.</p>"
            )
        self._send(self._page(
            size=size,
            area=area,
            distance=distance_text,
            urgency=urgency,
            result=rendered,
        ))


def main() -> None:
    parser = argparse.ArgumentParser(description="OxygenTracker web UI")
    parser.add_argument("--port", type=int, default=8023)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Serving on http://{args.host}:{args.port} — press Ctrl+C to stop")
    server.serve_forever()


if __name__ == "__main__":
    main()
