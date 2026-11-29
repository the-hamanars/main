#!/usr/bin/env python3
"""HTPOTENTIAL – PDF-Report- und History-Generator.

Aufruf (aus dem Projekt-Root, Windows: `python`, macOS/Linux: `python3`):
    python3 HTPOTENTIAL/scripts/generate_report.py HTPOTENTIAL/Research/YYYY-MM-DD/analysis.json

Liest die vom Agenten erstellte analysis.json, berechnet alle abgeleiteten
Kennzahlen deterministisch (keine Daten werden erfunden; fehlende Werte bleiben
"n. v."), erzeugt den PDF-Report in HTPOTENTIAL/Reports/ und schreibt die
Kennzahlen in HTPOTENTIAL/History/.

Abhängigkeit: reportlab  (pip install reportlab)
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from xml.sax.saxutils import escape

BASE = Path(__file__).resolve().parent.parent  # .../HTPOTENTIAL
REPORTS = BASE / "Reports"
HISTORY = BASE / "History"

SCORE_KEYS = [
    ("competition", "Creator-Konkurrenz", 30),
    ("unused_ideas", "Ungenutzte Content-Ideen", 25),
    ("visual_hooks", "Visuelles Hook-Potenzial", 20),
    ("quality_gap", "Qualitätslücke bestehender Videos", 15),
    ("format_variety", "Vielfalt der Content-Formate", 10),
]

HISTORY_FIELDS = [
    "analysis_date", "product", "creators_30d", "creators_7d", "creators_prev_7d",
    "ratio_7_30", "wow_change", "new_creators_7d", "videos_30d", "videos_per_creator",
    "top3_video_share", "competition_level", "score_points", "score_max_rated",
    "score_indicative", "complete", "category", "kalodata_url_de",
]


# ---------------------------------------------------------------- Berechnung
def num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def div(a, b):
    a, b = num(a), num(b)
    if a is None or b is None or b == 0:
        return None
    return a / b


def category(score):
    if score is None:
        return "nicht bewertbar"
    if score >= 80:
        return "Sehr hohes Potenzial – priorisieren"
    if score >= 65:
        return "Hohes Potenzial – Content produzieren"
    if score >= 45:
        return "Testprodukt – gezielt testen"
    return "Niedrige Priorität – zurückstellen"


def derive(p: dict) -> dict:
    m = p.get("metrics") or {}
    d = {}
    d["ratio_7_30"] = div(m.get("creators_7d"), m.get("creators_30d"))
    prev = num(m.get("creators_prev_7d"))
    cur = num(m.get("creators_7d"))
    d["wow_abs"] = (cur - prev) if prev is not None and cur is not None else None
    d["wow_change"] = div(d["wow_abs"], prev) if d["wow_abs"] is not None else None
    d["videos_per_creator"] = div(m.get("videos_30d"), m.get("creators_30d"))

    pts, max_rated, missing = 0.0, 0, []
    scores = p.get("scores") or {}
    for key, label, mx in SCORE_KEYS:
        s = scores.get(key) or {}
        v = num(s.get("points"))
        if v is None:
            missing.append(label)
            continue
        v = max(0.0, min(float(v), float(mx)))
        pts += v
        max_rated += mx
    d["score_points"] = round(pts, 1) if max_rated else None
    d["score_max_rated"] = max_rated
    d["complete"] = not missing
    d["missing_score_parts"] = missing
    if max_rated:
        d["score_indicative"] = round(pts / max_rated * 100, 1)
    else:
        d["score_indicative"] = None
    d["ranking_score"] = d["score_points"] if d["complete"] else d["score_indicative"]
    d["category"] = category(d["ranking_score"])
    if not d["complete"] and d["ranking_score"] is not None:
        d["category"] += " (vorläufig)"
    return d


# ---------------------------------------------------------------- Formatierung
def fmt(v, kind="int"):
    if v is None:
        return "n. v."
    if kind == "pct":
        return f"{v * 100:+.1f} %".replace(".", ",")
    if kind == "share":
        return f"{v * 100:.0f} %"
    if kind == "dec":
        return f"{v:.2f}".replace(".", ",")
    if isinstance(v, float) and not v.is_integer():
        return f"{v:.1f}".replace(".", ",")
    return str(int(v))


def score_txt(d):
    if d["score_points"] is None:
        return "UNVOLLSTÄNDIG – nicht bewertbar"
    if d["complete"]:
        return f"{fmt(d['score_points'])} / 100"
    return (f"UNVOLLSTÄNDIG: {fmt(d['score_points'])} / {d['score_max_rated']} "
            f"(Indikation {fmt(d['score_indicative'])} / 100)")


def trend_txt(p, d):
    m = p.get("metrics") or {}
    if d["wow_abs"] is None:
        return "n. v. (keine Vorwochendaten)"
    return (f"{fmt(m.get('creators_prev_7d'))} → {fmt(m.get('creators_7d'))} "
            f"({'+' if d['wow_abs'] >= 0 else ''}{fmt(d['wow_abs'])}; {fmt(d['wow_change'], 'pct')})")


# ---------------------------------------------------------------- History
def previous_history(date: str):
    if not HISTORY.exists():
        return None
    files = sorted(f for f in HISTORY.glob("????-??-??.json") if f.stem < date)
    if not files:
        return None
    try:
        return json.loads(files[-1].read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def write_history(date, rows):
    HISTORY.mkdir(parents=True, exist_ok=True)
    snap = HISTORY / f"{date}.json"
    existing = {}
    if snap.exists():
        try:
            existing = {r["product"]: r for r in json.loads(snap.read_text(encoding="utf-8"))["products"]}
        except (OSError, json.JSONDecodeError, KeyError, TypeError):
            existing = {}
    for r in rows:
        existing[r["product"]] = r  # gleiche Produkte am gleichen Tag überschreiben
    snap.write_text(json.dumps({"analysis_date": date, "products": list(existing.values())},
                               ensure_ascii=False, indent=2), encoding="utf-8")

    csv_path = HISTORY / "history.csv"
    old = []
    if csv_path.exists():
        with csv_path.open(encoding="utf-8", newline="") as f:
            old = [r for r in csv.DictReader(f, delimiter=";")]
    names = {r["product"] for r in rows}
    old = [r for r in old if not (r.get("analysis_date") == date and r.get("product") in names)]
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HISTORY_FIELDS, delimiter=";", extrasaction="ignore")
        w.writeheader()
        for r in old + rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in HISTORY_FIELDS})


# ---------------------------------------------------------------- PDF
def register_font():
    """Unicode-fähige Schrift suchen (Windows/macOS/Linux); sonst Helvetica."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    candidates = [
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        ("/Library/Fonts/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf"),
        ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/TTF/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"),
    ]
    for reg, bold in candidates:
        if Path(reg).exists() and Path(bold).exists():
            try:
                pdfmetrics.registerFont(TTFont("HTP", reg))
                pdfmetrics.registerFont(TTFont("HTP-Bold", bold))
                return "HTP", "HTP-Bold", True
            except Exception:  # noqa: BLE001
                continue
    return "Helvetica", "Helvetica-Bold", False


FALLBACK_MAP = {"→": "->", "≥": ">=", "≤": "<=", "≈": "~", "−": "-", "Δ": "Delta ", "✓": "x", "•": "-"}


def build_pdf(data, products, out_path, comparison):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import (KeepTogether, PageBreak, Paragraph, SimpleDocTemplate,
                                    Spacer, Table, TableStyle)

    font, bold, unicode_ok = register_font()

    def t(s):
        s = "" if s is None else str(s)
        if not unicode_ok:
            for k, v in FALLBACK_MAP.items():
                s = s.replace(k, v)
        return escape(s).replace("\n", "<br/>")

    ss = getSampleStyleSheet()
    ACCENT = colors.HexColor("#1F2A44")
    ACCENT2 = colors.HexColor("#E4405F")
    LIGHT = colors.HexColor("#F2F4F8")
    st = {
        "title": ParagraphStyle("t", parent=ss["Title"], fontName=bold, fontSize=22, textColor=ACCENT, alignment=TA_LEFT),
        "h1": ParagraphStyle("h1", parent=ss["Heading1"], fontName=bold, fontSize=15, textColor=ACCENT, spaceBefore=10, keepWithNext=1),
        "h2": ParagraphStyle("h2", parent=ss["Heading2"], fontName=bold, fontSize=12, textColor=ACCENT2, spaceBefore=8, keepWithNext=1),
        "h3": ParagraphStyle("h3", parent=ss["Heading3"], fontName=bold, fontSize=10, textColor=ACCENT, spaceBefore=6, keepWithNext=1),
        "p": ParagraphStyle("p", parent=ss["BodyText"], fontName=font, fontSize=9, leading=12),
        "small": ParagraphStyle("s", parent=ss["BodyText"], fontName=font, fontSize=7.5, leading=9.5),
        "cell": ParagraphStyle("c", parent=ss["BodyText"], fontName=font, fontSize=7.5, leading=9),
        "cellb": ParagraphStyle("cb", parent=ss["BodyText"], fontName=bold, fontSize=7, leading=8.5, textColor=colors.white),
    }
    P = lambda s, k="p": Paragraph(t(s), st[k])  # noqa: E731

    def table(rows, widths, header=True):
        body = [[Paragraph(t(c), st["cellb" if header and i == 0 else "cell"]) for c in r] for i, r in enumerate(rows)]
        tb = Table(body, colWidths=widths, repeatRows=1 if header else 0)
        style = [("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#C8CDD8")),
                 ("VALIGN", (0, 0), (-1, -1), "TOP"),
                 ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                 ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT])]
        if header:
            style.append(("BACKGROUND", (0, 0), (-1, 0), ACCENT))
        tb.setStyle(TableStyle(style))
        return tb

    W = A4[0] - 3 * cm
    date = data.get("analysis_date", "")
    period = data.get("period") or {}
    ranked = sorted(products, key=lambda x: (x[1]["ranking_score"] is None, -(x[1]["ranking_score"] or 0)))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(font, 7)
        canvas.setFillColor(colors.grey)
        canvas.drawString(1.5 * cm, 1 * cm, f"HTPOTENTIAL · TheHamanars · {date} · TikTok Shop Deutschland")
        canvas.drawRightString(A4[0] - 1.5 * cm, 1 * cm, f"Seite {doc.page}")
        canvas.restoreState()

    s = []
    s += [P("HTPOTENTIAL", "title"),
          P("TikTok Shop High-Ticket · Creator Competition & Content Potential Report", "h2"),
          P(f"Analysedatum: {date} · Befehl: {data.get('command', 'n. v.')} · "
            f"Markt: {data.get('market', 'TikTok Shop Deutschland')}"),
          P(f"Zeiträume: 30 Tage: {period.get('last_30d') or 'n. v.'} · 7 Tage: {period.get('last_7d') or 'n. v.'} · "
            f"Vorherige 7 Tage: {period.get('prev_7d') or 'n. v.'}", "small"),
          P("Hinweis: Keine GMV-, Umsatz- oder Provisionsbewertung. „n. v.“ = nicht verfügbar (nicht 0). "
            "Das Verhältnis 7T/30T ist kein Wachstumsmaß; Trends nur aus gleich langen Zeiträumen.", "small"),
          Spacer(1, 8)]

    # 1 Executive Summary
    s += [P("1. Executive Summary", "h1"), P(data.get("executive_summary") or "n. v.")]
    inc = [p["name"] for p, d in products if not d["complete"]]
    if inc:
        s.append(P("Unvollständige Bewertungen: " + ", ".join(inc), "small"))

    # 2 Ranking
    s += [P("2. Ranking aller analysierten Produkte", "h1")]
    rows = [["#", "Produkt", "Score", "Einstufung", "Konkurrenz"]]
    for i, (p, d) in enumerate(ranked, 1):
        rows.append([i, p.get("name"), score_txt(d), d["category"], p.get("competition_level") or "n. v."])
    s.append(table(rows, [0.7 * cm, 5 * cm, 4.3 * cm, 5 * cm, W - 15 * cm]))

    # 3-6 Kennzahlen
    s += [P("3.–6. Creator-Kennzahlen, Trend & Konkurrenz", "h1")]
    rows = [["Produkt", "Creator 30T", "Creator 7T", "7T / 30T", "Vorw. 7T", "Trend ggü. Vorwoche",
             "Neue Creator", "Videos 30T", "Ø Vid./ Creator", "Top-3 Anteil", "Konkurrenz"]]
    for p, d in ranked:
        m = p.get("metrics") or {}
        rows.append([p.get("name"), fmt(m.get("creators_30d")), fmt(m.get("creators_7d")),
                     fmt(d["ratio_7_30"], "dec"), fmt(m.get("creators_prev_7d")), trend_txt(p, d),
                     fmt(m.get("new_creators_7d")), fmt(m.get("videos_30d")),
                     fmt(d["videos_per_creator"], "dec"), fmt(num(m.get("top3_video_share")), "share"),
                     p.get("competition_level") or "n. v."])
    s.append(table(rows, [2.2 * cm] + [1.45 * cm] * 4 + [2.3 * cm] + [1.45 * cm] * 4 + [W - 2.2 * cm - 2.3 * cm - 8 * 1.45 * cm]))
    sell = [(p, p.get("metrics") or {}) for p, _ in ranked]
    if any(num(m.get("selling_creators_30d")) is not None or num(m.get("content_creators_30d")) is not None for _, m in sell):
        rows = [["Produkt", "Creator mit Videos 30T", "Creator mit Verkäufen 30T", "Kennzahl-Bezeichnung"]]
        for p, m in sell:
            rows.append([p.get("name"), fmt(m.get("content_creators_30d")), fmt(m.get("selling_creators_30d")),
                         m.get("creator_metric_label") or "n. v."])
        s += [Spacer(1, 6), table(rows, [5 * cm, 3.5 * cm, 3.5 * cm, W - 12 * cm])]

    # Vergleich mit Voranalyse
    if comparison:
        s += [P(f"Veränderung ggü. Voranalyse ({comparison['prev_date']})", "h1")]
        rows = [["Produkt", "Δ Creator 30T", "Δ Creator 7T", "Δ Videos 30T", "Δ Score", "Konkurrenz alt → neu"]]
        for c in comparison["rows"]:
            rows.append([c["product"], c["d_c30"], c["d_c7"], c["d_v30"], c["d_score"], c["comp"]])
        s.append(table(rows, [5 * cm, 2.3 * cm, 2.3 * cm, 2.3 * cm, 2.3 * cm, W - 14.2 * cm]))
        s.append(P("Vergleich setzt gleiche Zeitraumdefinitionen voraus (30T/7T rollierend).", "small"))

    # 7 Score-Details
    s += [P("7. Content-Potential-Score", "h1")]
    for p, d in ranked:
        sc = p.get("scores") or {}
        rows = [["Kategorie", "Punkte", "Begründung"]]
        for key, label, mx in SCORE_KEYS:
            e = sc.get(key) or {}
            v = num(e.get("points"))
            rows.append([label, f"{fmt(v)} / {mx}" if v is not None else f"n. v. / {mx}", e.get("reason") or "–"])
        rows.append(["Gesamt", score_txt(d), d["category"]])
        s.append(KeepTogether([P(p.get("name"), "h3"), table(rows, [4.5 * cm, 2.6 * cm, W - 7.1 * cm])]))

    # 8 Content-Gap je Produkt
    s += [PageBreak(), P("8. Individuelle Content-Gap-Analyse", "h1"),
          P("[BELEGT] = aus gesichteten Videos/Daten · [HYPOTHESE] = eigene kreative Einschätzung", "small")]
    for p, d in ranked:
        s.append(P(p.get("name"), "h2"))
        ca = p.get("content_analysis") or {}
        if ca:
            s.append(P("Content-Analyse (DE)", "h3"))
            s.append(table([["Kriterium", "Bewertung"]] + [[k, v] for k, v in ca.items()], [5 * cm, W - 5 * cm]))
        cg = p.get("content_gap") or {}
        if cg:
            s.append(P("Content Gap", "h3"))
            s.append(table([["Frage", "Antwort"]] + [[k, v] for k, v in cg.items()], [5 * cm, W - 5 * cm]))
        us = p.get("us_inspiration") or []
        if us:
            s.append(P("US-Inspiration (nur Formate/Hooks, nicht in Bewertung)", "h3"))
            for u in us:
                s.append(P(f"• {u}"))
        if not ca and not cg:
            s.append(P("Keine Content-Analyse vorhanden (n. v.)."))

    # 9 Angles
    s += [PageBreak(), P("9. Content-Angles für priorisierte Produkte (Score ≥ 65)", "h1")]
    prio = [(p, d) for p, d in ranked if d["ranking_score"] is not None and d["ranking_score"] >= 65]
    if not prio:
        s.append(P("Kein Produkt erreicht aktuell ≥ 65 Punkte."))
    for p, d in prio:
        s.append(P(f"{p.get('name')} – {score_txt(d)}", "h2"))
        angles = p.get("angles") or []
        if len(angles) < 5:
            s.append(P(f"Achtung: nur {len(angles)} von 5 Angles hinterlegt.", "small"))
        for i, a in enumerate(angles, 1):
            rows = [["Feld", f"Angle {i}: {a.get('format', '')}"],
                    ["Visueller Hook", a.get("visual_hook")], ["Gesprochener Hook", a.get("spoken_hook")],
                    ["Produktdemonstration", a.get("demo")], ["Szenenidee", a.get("scene")],
                    ["Requisiten", a.get("props")], ["Warum Potenzial", a.get("why")],
                    ["Produktionsaufwand", a.get("effort")]]
            s += [KeepTogether([table(rows, [4 * cm, W - 4 * cm])]), Spacer(1, 5)]

    # 10 Top 5
    s += [P("10. Top 5 für die nächste Content-Produktion", "h1")]
    rows = [["#", "Produkt", "Score", "Einstufung"]]
    for i, (p, d) in enumerate([x for x in ranked if x[1]["ranking_score"] is not None][:5], 1):
        rows.append([i, p.get("name"), score_txt(d), d["category"]])
    s.append(table(rows, [0.8 * cm, 6 * cm, 5 * cm, W - 11.8 * cm]))

    # 11 Quellen
    s += [P("11. Quellen, Produktlinks und Analysezeitraum", "h1"),
          P(f"30 Tage: {period.get('last_30d') or 'n. v.'} · 7 Tage: {period.get('last_7d') or 'n. v.'} · "
            f"Vorherige 7 Tage: {period.get('prev_7d') or 'n. v.'}", "small")]
    for p, _ in ranked:
        s.append(P(f"{p.get('name')}: DE {p.get('kalodata_url_de') or 'n. v.'}"
                   + (f" · US {p['kalodata_url_us']}" if p.get("kalodata_url_us") else ""), "small"))
        for v in p.get("videos_reviewed") or []:
            s.append(P(f"   Video: {v}", "small"))
    for src in data.get("sources") or []:
        s.append(P(f"• {src}", "small"))

    # 12 Einschränkungen
    s += [P("12. Fehlende Daten und Einschränkungen", "h1")]
    any_gap = False
    for p, d in ranked:
        gaps = list(p.get("data_gaps") or [])
        if d["missing_score_parts"]:
            gaps.append("Nicht bewertete Score-Kategorien: " + ", ".join(d["missing_score_parts"]))
        if gaps:
            any_gap = True
            s.append(P(p.get("name"), "h3"))
            for g in gaps:
                s.append(P(f"• {g}", "small"))
    for lim in data.get("limitations") or []:
        any_gap = True
        s.append(P(f"• {lim}", "small"))
    if not any_gap:
        s.append(P("Keine Einschränkungen dokumentiert."))

    doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm,
                            topMargin=1.5 * cm, bottomMargin=1.6 * cm, title=f"HTPOTENTIAL {date}",
                            author="HTPOTENTIAL · TheHamanars")
    doc.build(s, onFirstPage=footer, onLaterPages=footer)


# ---------------------------------------------------------------- Main
def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    src = Path(argv[1])
    data = json.loads(src.read_text(encoding="utf-8"))
    date = data.get("analysis_date")
    if not date:
        print("Fehler: analysis_date fehlt in der JSON-Datei.")
        return 1
    products = [(p, derive(p)) for p in data.get("products") or []]
    if not products:
        print("Fehler: keine Produkte in der JSON-Datei.")
        return 1

    rows = []
    for p, d in products:
        m = p.get("metrics") or {}
        rows.append({
            "analysis_date": date, "product": p.get("name"),
            "creators_30d": num(m.get("creators_30d")), "creators_7d": num(m.get("creators_7d")),
            "creators_prev_7d": num(m.get("creators_prev_7d")),
            "ratio_7_30": None if d["ratio_7_30"] is None else round(d["ratio_7_30"], 4),
            "wow_change": None if d["wow_change"] is None else round(d["wow_change"], 4),
            "new_creators_7d": num(m.get("new_creators_7d")), "videos_30d": num(m.get("videos_30d")),
            "videos_per_creator": None if d["videos_per_creator"] is None else round(d["videos_per_creator"], 3),
            "top3_video_share": num(m.get("top3_video_share")),
            "competition_level": p.get("competition_level"), "score_points": d["score_points"],
            "score_max_rated": d["score_max_rated"], "score_indicative": d["score_indicative"],
            "complete": d["complete"], "category": d["category"], "kalodata_url_de": p.get("kalodata_url_de"),
        })

    comparison = None
    prev = previous_history(date)
    if prev:
        pm = {r.get("product"): r for r in prev.get("products") or []}

        def delta(a, b, k="int"):
            if num(a) is None or num(b) is None:
                return "n. v."
            v = a - b
            return ("+" if v >= 0 else "") + fmt(float(v) if k == "f" else v)

        crow = []
        for r in rows:
            o = pm.get(r["product"])
            if not o:
                crow.append({"product": r["product"], "d_c30": "neu", "d_c7": "neu", "d_v30": "neu",
                             "d_score": "neu", "comp": f"– → {r['competition_level'] or 'n. v.'}"})
                continue
            crow.append({"product": r["product"], "d_c30": delta(r["creators_30d"], o.get("creators_30d")),
                         "d_c7": delta(r["creators_7d"], o.get("creators_7d")),
                         "d_v30": delta(r["videos_30d"], o.get("videos_30d")),
                         "d_score": delta(r["score_points"] if r["complete"] else None,
                                          o.get("score_points") if o.get("complete") else None, "f"),
                         "comp": f"{o.get('competition_level') or 'n. v.'} → {r['competition_level'] or 'n. v.'}"})
        comparison = {"prev_date": prev.get("analysis_date"), "rows": crow}

    REPORTS.mkdir(parents=True, exist_ok=True)
    out = REPORTS / f"HTPOTENTIAL_{date}.pdf"
    n = 2
    while out.exists():
        out = REPORTS / f"HTPOTENTIAL_{date}_{n}.pdf"
        n += 1
    try:
        build_pdf(data, products, out, comparison)
    except ImportError:
        print("Fehler: reportlab fehlt. Installation: pip install reportlab")
        return 1
    write_history(date, rows)
    print(f"PDF-Report: {out.relative_to(BASE.parent)}")
    print(f"History:    {(HISTORY / 'history.csv').relative_to(BASE.parent)}")
    if comparison:
        print(f"Vergleich mit Voranalyse vom {comparison['prev_date']} enthalten.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
