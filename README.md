# Powerball History Checker

Download Australian Powerball draw results and compare purchased entries with
all historical draws of the same format, regardless of purchase date. The
checker reports matching prize divisions and the draw and purchased numbers;
it does not calculate cash payouts.

## Requirements

- Python 3 (standard library only).
- Internet access to download results.

## Check purchased entries

Edit `purchased_numbers.json`, or copy
`purchased_numbers.template.json` to get an example entry. Then run:

```powershell
python3 powerball_results.py check
```

By default, the script reads `purchased_numbers.json` and
`powerball_results_1996-2026.json` from its own directory, and writes the
report as JSON to standard output. To save the report or use other files:

```powershell
python3 powerball_results.py check --tickets purchased_numbers.json --results powerball_results_1996-2026.json --output results.json
```

Each winning result includes the ticket ID, purchase and draw dates, draw
numbers and Powerball, purchased numbers and Powerball, matched main-number
count, and the prize division or divisions. Filter the report with `jq`, for
example:

```sh
jq -c '.results[] | select(.divisions | index("Division 5"))' results.json
```

## Purchase file format

The purchase file is a JSON object with a `tickets` array. Each entry contains:

```json
{
  "ticket_id": "example-game-1",
  "purchase_date": "2026-12-01",
  "numbers": [1, 2, 5, 8, 10, 21, 33],
  "powerball": 15
}
```

The number of main selections determines the game format:

| Main selections | Valid main numbers | Powerball range | Entry |
|---:|---:|---:|---|
| 5 | 1–45 | 1–45 | Historical 5-number format |
| 6 | 1–40 | 1–20 | Historical 6-number format |
| 7 | 1–35 | 1–20 | Standard |
| 8 | 1–35 | 1–20 | System 8, checked as its eight 7-number combinations |

Use `99` for the Powerball on a PowerHit entry. The checker treats it as
covering every Powerball and reports all divisions the entry would have
matched.

Entries are compared with every draw of the same format. The purchase date is
preserved in the report but does not limit historical comparisons. A System 8
result reports how many of its eight main selections appeared
in the draw; divisions are determined from the corresponding 7-number
combinations.

## Download draw results

Use the Python script to fetch results for a year range from SmartLottos:

```powershell
python .\powerball_results.py download --start-year 1996 --end-year 2026 --output powerball_results_1996-2026.json
```

The year range must be between 1996 and 2026. The output JSON includes draw
dates, main numbers, Powerball numbers, and the format for each draw.

The checker can also use custom input paths:

```powershell
python .\powerball_results.py check --tickets purchased_numbers.json --results powerball_results_1996-2026.json
```

## Data files

- `purchased_numbers.json` — purchased game entries.
- `purchased_numbers.template.json` — sample purchase-file structure.
- `powerball_results_1996-2026.json` — historical draw archive.
- `powerball_results_2018-2026.json` — historical draw archive in modern draw format 7 of 35 main balls, 1 of 20 powerballs.
- `powerball_2026_results.json` — 2026 draw results.
- `powerball_results.py` — Python results downloader and ticket checker.
- `powerball_check.py` — compatibility command for checking tickets.
