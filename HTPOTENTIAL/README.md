# HTPOTENTIAL

TikTok Shop High-Ticket Creator Competition & Content Potential Analyst für TheHamanars.
Agent-Definition: `.claude/agents/htpotential.md`

## Ordner

| Ordner | Inhalt |
|---|---|
| `Input/` | **`HTP_Produktliste.csv`** (`produktname,kalodata_link`) – einzige Produktdatenquelle des Agenten. Andere Dateien hier (z. B. `products.csv`) werden ignoriert. |
| `Research/` | Rohdaten und `analysis.json` je Analysetag (`Research/YYYY-MM-DD/`) |
| `Reports/` | PDF-Reports `HTPOTENTIAL_YYYY-MM-DD.pdf` |
| `History/` | `history.csv` + Tages-Snapshots `YYYY-MM-DD.json` für Trendvergleiche |
| `scripts/` | `generate_report.py` (PDF + History aus `analysis.json`) |

## Befehle (in Claude Code)

- `HTPOTENTIAL ALL`
- `HTPOTENTIAL [Produktname]`
- `HTPOTENTIAL TOP5`
- `HTPOTENTIAL UPDATE`
- `HTPOTENTIAL CONTENT [Produktname]`

## Voraussetzungen

- Browserzugriff mit eingeloggter Kalodata-Sitzung (Claude in Chrome oder eingebauter Browser der Claude-Desktop-App), Region Deutschland.
- Python 3 + `pip install reportlab` für den PDF-Report.
- Keine Zugangsdaten, Cookies oder API-Schlüssel in diesem Ordner speichern.
