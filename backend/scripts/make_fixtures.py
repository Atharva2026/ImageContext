"""Build recorded FakeProvider fixtures for the sample images in samples/.

The model outputs below are hand-written to match what is drawn in each sample, with boxes measured from
the source SVGs. Keys are computed from the *sanitised* bytes (what the provider actually receives), plus a
perceptual hash so a re-encode still matches.

    uv run python scripts/make_fixtures.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.pipeline.ingest import ingest  # noqa: E402
from app.pipeline.validate import validate  # noqa: E402


def ev(id_, box, conf):
    return {"id": id_, "box_2d": box, "confidence": conf}


FIXTURES = {
    "travel-dashboard": {
        "route": {"type": "ui", "confidence": 0.94, "secondary_type": None},
        "mode": "ui",
        "doc": {
            "image_type": "web app dashboard screenshot",
            "title": "A travel dashboard, {mid-booking}",
            "summary": "A travel-booking dashboard with a dark sidebar, a pill search field and one upcoming trip card. "
            "The primary action is a blue “Book flight” button beside a 30-day price trend. One destination name is cut off.",
            # All visible text in reading order. Text that repeats a component's label inside that component
            # (button captions, the search placeholder) is folded into the component by elements().
            "text": [
                {**ev("el_13", [50, 53, 78, 110], 0.97), "text": "Wayfare", "role": "heading"},
                {**ev("el_14", [143, 36, 165, 86], 0.95), "text": "Overview", "role": "list_item"},
                {**ev("el_15", [199, 36, 221, 62], 0.96), "text": "Trips", "role": "list_item"},
                {**ev("el_16", [255, 36, 277, 85], 0.95), "text": "Bookings", "role": "list_item"},
                {**ev("el_17", [311, 36, 333, 70], 0.95), "text": "Saved", "role": "list_item"},
                {**ev("el_18", [367, 36, 389, 90], 0.95), "text": "Messages", "role": "list_item"},
                {**ev("el_19", [60, 226, 82, 331], 0.94), "text": "Search destinations", "role": "label"},
                {**ev("el_20", [62, 878, 81, 910], 0.9), "text": "USD ▾", "role": "button"},
                {**ev("el_21", [60, 943, 83, 953], 0.88), "text": "M", "role": "label"},
                {**ev("el_3", [135, 181, 185, 442], 0.98), "text": "Good morning, Mira", "role": "heading"},
                {
                    **ev("el_22", [201, 183, 223, 307], 0.95),
                    "text": "3 trips planned for 2027",
                    "role": "body",
                },
                {**ev("el_5", [493, 196, 530, 318], 0.42), "text": "Bali, Indon…", "role": "heading"},
                {
                    **ev("el_23", [546, 198, 566, 344], 0.92),
                    "text": "Mar 14 – Mar 22 · 2 travellers",
                    "role": "body",
                },
                {**ev("el_24", [597, 198, 616, 262], 0.94), "text": "CONFIRMED", "role": "label"},
                {**ev("el_25", [587, 464, 619, 517], 0.96), "text": "$1,284", "role": "body"},
                {**ev("el_26", [281, 606, 305, 675], 0.96), "text": "Price trend", "role": "heading"},
                {**ev("el_27", [285, 888, 304, 944], 0.93), "text": "Last 30 days", "role": "caption"},
                {**ev("el_28", [592, 620, 616, 689], 0.97), "text": "Book flight", "role": "button"},
                {**ev("el_29", [592, 778, 616, 847], 0.96), "text": "Manage trip", "role": "button"},
                {**ev("el_30", [709, 200, 733, 306], 0.96), "text": "Recent bookings", "role": "heading"},
                {**ev("el_31", [779, 200, 799, 278], 0.94), "text": "Lisbon → Porto", "role": "list_item"},
                {**ev("el_32", [779, 475, 799, 545], 0.93), "text": "Train · Feb 02", "role": "list_item"},
                {**ev("el_33", [779, 888, 799, 906], 0.95), "text": "$64", "role": "list_item"},
                {**ev("el_34", [846, 200, 866, 269], 0.94), "text": "Hotel Avenida", "role": "list_item"},
                {**ev("el_35", [846, 475, 866, 559], 0.93), "text": "3 nights · Feb 02", "role": "list_item"},
                {**ev("el_36", [846, 888, 866, 913], 0.95), "text": "$412", "role": "list_item"},
                {**ev("el_37", [913, 200, 933, 264], 0.94), "text": "SFO → DPS", "role": "list_item"},
                {**ev("el_38", [913, 475, 933, 547], 0.93), "text": "Flight · Mar 14", "role": "list_item"},
                {**ev("el_39", [913, 888, 933, 913], 0.95), "text": "$808", "role": "list_item"},
                {**ev("el_40", [925, 36, 944, 72], 0.9), "text": "Settings", "role": "list_item"},
            ],
            "tags": ["dashboard", "travel", "booking", "sidebar layout"],
            "uncertain": [{"ref_id": "el_5", "note": "Text is truncated by the card width."}],
            "tables": [
                {
                    **ev("el_41", [770, 195, 940, 920], 0.9),
                    "caption": "Recent bookings",
                    "has_header": False,
                    "rows": [
                        ["Lisbon → Porto", "Train · Feb 02", "$64"],
                        ["Hotel Avenida", "3 nights · Feb 02", "$412"],
                        ["SFO → DPS", "Flight · Mar 14", "$808"],
                    ],
                }
            ],
            "payload": {
                "mode": "ui",
                "layout_type": "fixed sidebar + main content",
                "regions": [],
                "components": [
                    {
                        **ev("el_1", [0, 0, 1000, 150], 0.97),
                        "kind": "nav",
                        "label": "Sidebar navigation",
                        "parent_id": None,
                    },
                    {
                        **ev("el_2", [40, 181, 100, 563], 0.93),
                        "kind": "input",
                        "label": "Search destinations",
                        "parent_id": None,
                    },
                    {
                        **ev("el_4", [250, 181, 640, 563], 0.91),
                        "kind": "card",
                        "label": "Upcoming trip card",
                        "parent_id": None,
                    },
                    {
                        **ev("el_6", [570, 588, 635, 738], 0.96),
                        "kind": "button",
                        "label": "Book flight",
                        "parent_id": None,
                    },
                    {
                        **ev("el_7", [250, 588, 540, 975], 0.56),
                        "kind": "chart",
                        "label": "Price trend sparkline",
                        "parent_id": None,
                    },
                    {
                        **ev("el_8", [570, 750, 635, 888], 0.95),
                        "kind": "button",
                        "label": "Manage trip",
                        "parent_id": None,
                    },
                    {
                        **ev("el_9", [270, 194, 470, 550], 0.9),
                        "kind": "image",
                        "label": "Trip destination photo",
                        "parent_id": "el_4",
                    },
                    {
                        **ev("el_10", [680, 181, 960, 975], 0.93),
                        "kind": "list",
                        "label": "Recent bookings list",
                        "parent_id": None,
                    },
                    {
                        **ev("el_11", [48, 863, 92, 925], 0.88),
                        "kind": "button",
                        "label": "USD ▾",
                        "parent_id": None,
                    },
                    {
                        **ev("el_12", [44, 934, 96, 966], 0.9),
                        "kind": "image",
                        "label": "Account avatar",
                        "parent_id": None,
                    },
                ],
                "typography_hints": [
                    "bold geometric sans-serif headings",
                    "regular sans-serif body, muted grey secondary text",
                ],
                "interactions": [
                    "Book flight → opens flight booking",
                    "Search destinations → search as you type",
                    "Sidebar items → switch section",
                    "Manage trip → opens the trip details",
                    "USD ▾ → changes the display currency",
                ],
            },
        },
        "read_region": {"el_5": {"text": "Bali, Indonesia", "confidence": 0.81}},
    },
    "network-diagram": {
        "route": {"type": "diagram", "confidence": 0.91, "secondary_type": "document"},
        "mode": "diagram",
        "doc": {
            "image_type": "hand-drawn network architecture diagram",
            "title": "A request path, {sketched}",
            "summary": "A hand-drawn request path: a client talks HTTPS to a load balancer, which fans out to two app servers "
            "that both write to PostgreSQL. A dashed box near the database is probably a cache, but its label is unclear.",
            # Node labels live on the entities; `text` holds the rest of the writing on the page.
            "text": [
                {**ev("el_8", [56, 50, 106, 301], 0.9), "text": "Request path — week 6", "role": "heading"},
                {**ev("el_6", [454, 200, 481, 278], 0.88), "text": "HTTPS :443", "role": "label"},
                {
                    **ev("el_9", [900, 50, 930, 414], 0.84),
                    "text": "round-robin · sticky sessions off · health check /healthz",
                    "role": "caption",
                },
            ],
            "tags": ["networking", "load balancing", "architecture", "CN"],
            "uncertain": [
                {"ref_id": "el_7", "note": "Smudged handwriting; the second letter could be “e” or “c”."}
            ],
            "payload": {
                "mode": "diagram",
                "entities": [
                    {**ev("el_1", [420, 50, 560, 188], 0.97), "text": "Client", "role": "label"},
                    {**ev("el_2", [420, 275, 560, 450], 0.95), "text": "Load balancer", "role": "label"},
                    {**ev("el_3", [220, 550, 360, 725], 0.94), "text": "App server A", "role": "label"},
                    {**ev("el_4", [620, 550, 760, 725], 0.94), "text": "App server B", "role": "label"},
                    {**ev("el_5", [398, 813, 592, 950], 0.92), "text": "PostgreSQL", "role": "label"},
                    {**ev("el_7", [160, 813, 230, 938], 0.48), "text": "Reclis?", "role": "label"},
                ],
                "relationships": [
                    {"from_id": "el_1", "to_id": "el_2", "label": "HTTPS :443"},
                    {"from_id": "el_2", "to_id": "el_3", "label": None},
                    {"from_id": "el_2", "to_id": "el_4", "label": None},
                    {"from_id": "el_3", "to_id": "el_5", "label": None},
                    {"from_id": "el_4", "to_id": "el_5", "label": None},
                ],
                "process_steps": [
                    "The client sends an HTTPS request on port 443 to the load balancer.",
                    "The load balancer forwards it to app server A or B.",
                    "The app server reads from or writes to PostgreSQL.",
                ],
                "explanation": "Requests enter through one load balancer, which spreads them round-robin across two "
                "identical app servers (no sticky sessions, health-checked on /healthz) so either can fail without taking "
                "the site down. Both servers share one PostgreSQL database. The dashed box is a planned cache that is not "
                "connected yet.",
            },
        },
        "read_region": {"el_7": {"text": "Redis?", "confidence": 0.74}},
    },
    "handwritten-notes": {
        "route": {"type": "document", "confidence": 0.89, "secondary_type": "diagram"},
        "mode": "document",
        "doc": {
            "image_type": "handwritten lecture notes",
            "title": "Notes on the {handshake}",
            "summary": "Lecture notes on the TCP three-way handshake: a client–server sequence sketch with SYN, SYN-ACK and "
            "ACK arrows, the sequence-number rule, and a smudged note about round-trip time.",
            "text": [
                {**ev("el_1", [54, 120, 108, 676], 0.96), "text": "TCP 3-way handshake", "role": "heading"},
                {**ev("el_8", [197, 158, 230, 242], 0.92), "text": "client", "role": "label"},
                {**ev("el_9", [197, 718, 230, 803], 0.92), "text": "server", "role": "label"},
                {**ev("el_3", [281, 377, 328, 508], 0.93), "text": "SYN →", "role": "label"},
                {**ev("el_4", [373, 396, 430, 614], 0.91), "text": "← SYN-ACK", "role": "label"},
                {**ev("el_5", [500, 396, 547, 524], 0.92), "text": "ACK →", "role": "label"},
                {**ev("el_10", [771, 119, 808, 422], 0.88), "text": "then data flows ⇄", "role": "body"},
                {**ev("el_7", [869, 130, 905, 314], 0.37), "text": "RTT ≈ 1.5?", "role": "body"},
            ],
            "tags": ["TCP", "networking", "lecture notes", "handwriting"],
            "uncertain": [
                {"ref_id": "el_7", "note": "Coffee stain over the line; the question mark may be a smudge."}
            ],
            "payload": {
                "mode": "document",
                "handwritten": True,
                "language": "en",
                "equations": [
                    {**ev("el_6", [670, 120, 708, 523], 0.86), "latex": r"seq = x + 1,\quad ack = y + 1"}
                ],
                "tables": [],
                "figures": [
                    {**ev("el_2", [192, 180, 615, 780], 0.9), "label": "Client–server sequence sketch"}
                ],
            },
        },
        "read_region": {"el_7": {"text": "RTT ≈ 1.5", "confidence": 0.7}},
    },
    "revenue-chart": {
        "route": {"type": "chart", "confidence": 0.97, "secondary_type": None},
        "mode": "chart",
        "doc": {
            "image_type": "bar chart",
            "title": "Revenue, {by quarter}",
            "summary": "A vertical bar chart of 2026 revenue by quarter in USD millions. Revenue rises every quarter, from 4.4 "
            "in Q1 to 11.0 in Q4; the Q4 bar is highlighted and footnoted as including a one-off licence deal.",
            "text": [
                {
                    **ev("el_1", [71, 75, 120, 392], 0.98),
                    "text": "Revenue by quarter, 2026",
                    "role": "heading",
                },
                {**ev("el_2", [135, 75, 160, 158], 0.94), "text": "USD, millions", "role": "caption"},
                {**ev("el_8", [288, 98, 313, 113], 0.93), "text": "11", "role": "label"},
                {**ev("el_9", [438, 105, 463, 113], 0.93), "text": "8", "role": "label"},
                {**ev("el_10", [588, 105, 613, 113], 0.93), "text": "5", "role": "label"},
                {**ev("el_11", [738, 105, 763, 113], 0.93), "text": "2", "role": "label"},
                {**ev("el_12", [838, 105, 863, 113], 0.93), "text": "0", "role": "label"},
                {**ev("el_13", [593, 227, 621, 248], 0.95), "text": "4.4", "role": "label"},
                {**ev("el_14", [483, 415, 510, 435], 0.95), "text": "6.6", "role": "label"},
                {**ev("el_15", [433, 602, 461, 623], 0.95), "text": "7.6", "role": "label"},
                {**ev("el_16", [263, 786, 291, 814], 0.95), "text": "11.0", "role": "label"},
                {**ev("el_17", [873, 227, 901, 248], 0.96), "text": "Q1", "role": "label"},
                {**ev("el_18", [873, 415, 901, 435], 0.96), "text": "Q2", "role": "label"},
                {**ev("el_19", [873, 602, 901, 623], 0.96), "text": "Q3", "role": "label"},
                {**ev("el_20", [873, 790, 901, 810], 0.96), "text": "Q4", "role": "label"},
                {
                    **ev("el_7", [942, 756, 965, 942], 0.58),
                    "text": "* Q4 includes one-off licence deal",
                    "role": "caption",
                },
            ],
            "tags": ["chart", "revenue", "quarterly", "bar chart"],
            "uncertain": [],
            "payload": {
                "mode": "chart",
                "chart_type": "column",
                "title": "Revenue by quarter, 2026",
                "x_axis": {"label": "Quarter", "unit": None},
                "y_axis": {"label": "Revenue", "unit": "USD millions"},
                "series": [
                    {
                        **ev("el_3", [300, 181, 850, 856], 0.95),
                        "name": "Revenue 2026",
                        "points": [
                            {"x": "Q1", "y": 4.4},
                            {"x": "Q2", "y": 6.6},
                            {"x": "Q3", "y": 7.6},
                            {"x": "Q4", "y": 11.0},
                        ],
                    }
                ],
                "trends": [
                    "Revenue grows every quarter.",
                    "Q4 is 2.5× Q1, partly from a one-off licence deal (footnote).",
                ],
                "explanation": "Quarterly revenue more than doubles across 2026. The footnote warns that Q4 includes a "
                "one-off deal, so the Q3 → Q4 jump overstates the underlying trend.",
            },
        },
        "read_region": {"el_7": {"text": "* Q4 includes one-off licence deal", "confidence": 0.92}},
    },
    "login-screen": {
        "route": {"type": "ui", "confidence": 0.96, "secondary_type": None},
        "mode": "ui",
        "doc": {
            "image_type": "sign-in page screenshot",
            "title": "A sign-in screen, {split}",
            "summary": "A split-screen sign-in page: an illustrated panel on the left and a white form card on the right with "
            "email and password fields, a primary “Sign in” button and a “Forgot password?” link.",
            "text": [
                {**ev("el_7", [87, 50, 129, 137], 0.96), "text": "Wayfare", "role": "heading"},
                {**ev("el_2", [253, 600, 299, 773], 0.98), "text": "Welcome back", "role": "heading"},
                {
                    **ev("el_8", [317, 600, 340, 755], 0.95),
                    "text": "Sign in to plan your next trip",
                    "role": "body",
                },
                {**ev("el_9", [395, 600, 414, 627], 0.95), "text": "Email", "role": "label"},
                {**ev("el_10", [515, 600, 534, 647], 0.95), "text": "Password", "role": "label"},
                {**ev("el_11", [672, 706, 696, 750], 0.97), "text": "Sign in", "role": "button"},
                {**ev("el_12", [745, 675, 764, 760], 0.92), "text": "Forgot password?", "role": "other"},
            ],
            "tags": ["auth", "sign in", "form", "split layout"],
            "uncertain": [],
            "payload": {
                "mode": "ui",
                "layout_type": "two-column split",
                "regions": [],
                "components": [
                    {
                        **ev("el_1", [0, 0, 1000, 475], 0.93),
                        "kind": "image",
                        "label": "Hero illustration",
                        "parent_id": None,
                    },
                    {
                        **ev("el_3", [425, 600, 485, 875], 0.96),
                        "kind": "input",
                        "label": "Email",
                        "parent_id": None,
                    },
                    {
                        **ev("el_4", [545, 600, 605, 875], 0.96),
                        "kind": "input",
                        "label": "Password",
                        "parent_id": None,
                    },
                    {
                        **ev("el_5", [650, 600, 714, 875], 0.97),
                        "kind": "button",
                        "label": "Sign in",
                        "parent_id": None,
                    },
                    {
                        **ev("el_6", [743, 675, 770, 770], 0.9),
                        "kind": "text",
                        "label": "Forgot password?",
                        "parent_id": None,
                    },
                ],
                "typography_hints": ["large bold sans-serif heading", "small grey field labels"],
                "interactions": ["Sign in → submits the form", "Forgot password? → opens reset flow"],
            },
        },
        "read_region": {},
    },
}


def _travel_v2() -> dict:
    """The redesigned dashboard in samples/travel-dashboard-v2.png (see scripts/make_v2_sample.py)."""
    import copy

    fx = copy.deepcopy(FIXTURES["travel-dashboard"])
    doc = fx["doc"]
    doc["summary"] = doc["summary"].replace("“Book flight”", "“Book now”")
    text = {t["id"]: t for t in doc["text"]}
    text["el_3"].update(text="Good evening, Mira", box_2d=[135, 181, 185, 413])
    text["el_28"].update(text="Book now", box_2d=[592, 661, 616, 727])
    doc["text"] = [t for t in doc["text"] if t["id"] != "el_29"]
    doc["text"].append(
        {**ev("el_42", [285, 720, 304, 783], 0.93), "text": "Price alert on", "role": "caption"}
    )
    p = doc["payload"]
    p["components"] = [c for c in p["components"] if c["id"] != "el_8"]
    for c in p["components"]:
        if c["id"] == "el_6":
            c.update(label="Book now", box_2d=[570, 588, 635, 800])
    p["interactions"] = [
        i.replace("Book flight", "Book now") for i in p["interactions"] if not i.startswith("Manage trip")
    ]
    return fx


FIXTURES["travel-dashboard-v2"] = _travel_v2()


def main() -> None:
    out_dir = ROOT / "tests" / "fixtures" / "recorded"
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, fx in FIXTURES.items():
        ing = ingest((ROOT / "samples" / f"{name}.png").read_bytes())
        doc, errors = validate(fx["doc"], fx["mode"])
        if errors:
            raise SystemExit(f"{name}: fixture does not validate: {errors}")
        record = {
            "name": name,
            "sha256": ing.sha256,
            "phash": ing.phash,
            "route": fx["route"],
            "extract": {fx["mode"]: fx["doc"]},
            "read_region": fx["read_region"],
        }
        (out_dir / f"{name}.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
        print(f"{name}: {ing.sha256[:12]} phash={ing.phash}")


if __name__ == "__main__":
    main()
