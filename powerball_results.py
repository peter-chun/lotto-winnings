#!/usr/bin/env python3
"""Download Australian Powerball results and check purchased entries."""

import argparse
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path


FORMATS = {
    5: (45, 45, 5, "5/45 + 1/45 Powerball"),
    6: (40, 20, 6, "6/40 + 1/20 Powerball"),
    7: (35, 20, 7, "7/35 + 1/20 Powerball"),
    8: (35, 20, 7, "System 8 over 7/35 + 1/20 Powerball"),
}
DIVISION_PATTERNS = {
    5: {
        (5, True): 1,
        (5, False): 2,
        (4, True): 3,
        (3, True): 4,
        (4, False): 5,
        (2, True): 6,
        (3, False): 7,
    },
    6: {
        (6, True): 1,
        (6, False): 2,
        (5, True): 3,
        (5, False): 4,
        (4, True): 5,
        (3, True): 6,
        (4, False): 7,
        (2, True): 8,
    },
    7: {
        (7, True): 1,
        (7, False): 2,
        (6, True): 3,
        (6, False): 4,
        (5, True): 5,
        (4, True): 6,
        (5, False): 7,
        (3, True): 8,
        (2, True): 9,
    },
}
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
LIST_ITEM_PATTERN = re.compile(r"<li\b[^>]*>.*?</li>", re.DOTALL)
MAIN_NUMBERS_PATTERN = re.compile(
    r"(?s)<span\b"
    r'(?=[^>]*class="[^"]*\bfont-mono\b[^"]*")'
    r'(?=[^>]*class="[^"]*\bfont-semibold\b[^"]*")[^>]*>'
    r"(.*?)</span>"
)
POWERBALL_PATTERN = re.compile(
    r'(?s)<span\b(?=[^>]*title="Powerball")[^>]*>.*?</span>\s*(\d+)\s*</span>'
)


def parse_date(value, label):
    if not isinstance(value, str) or not DATE_PATTERN.fullmatch(value):
        raise ValueError(f"{label} must use YYYY-MM-DD format.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{label} is not a valid date: {value}") from exc


def parse_integer(value, label):
    if isinstance(value, bool):
        raise ValueError(f"{label} must be an integer.")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and re.fullmatch(r"[+-]?\d+", value):
        return int(value)
    raise ValueError(f"{label} must be an integer.")


def get_format(number_count, label):
    try:
        main_max, powerball_max, draw_main_count, format_label = FORMATS[number_count]
    except KeyError as exc:
        raise ValueError(
            f"{label} has an unsupported number count: {number_count}."
        ) from exc
    return main_max, powerball_max, draw_main_count, format_label


def validate_line(numbers, powerball, label, main_count, main_max, powerball_max,
                  allow_powerhit=False):
    if not isinstance(numbers, list) or len(numbers) != main_count:
        raise ValueError(f"{label} must contain exactly {main_count} main numbers.")

    parsed_numbers = [
        parse_integer(number, f"{label} main number") for number in numbers
    ]
    if any(number < 1 or number > main_max for number in parsed_numbers):
        raise ValueError(
            f"{label} main numbers must be from 1 to {main_max}."
        )
    if len(set(parsed_numbers)) != main_count:
        raise ValueError(f"{label} main numbers must be unique.")

    parsed_powerball = parse_integer(powerball, f"{label} Powerball")
    if parsed_powerball == 99 and allow_powerhit:
        return parsed_numbers, parsed_powerball
    if parsed_powerball < 1 or parsed_powerball > powerball_max:
        raise ValueError(
            f"{label} Powerball must be from 1 to {powerball_max}"
            + (" or 99 for PowerHit." if allow_powerhit else ".")
        )
    return parsed_numbers, parsed_powerball


def read_json(path, description):
    try:
        with path.open("r", encoding="utf-8-sig") as file:
            return json.load(file)
    except OSError as exc:
        raise ValueError(f"Could not read {description} file '{path}': {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Invalid JSON in {description} file '{path}': {exc}"
        ) from exc


def load_draws(results_data):
    if not isinstance(results_data, dict) or not isinstance(
        results_data.get("draws"), list
    ):
        raise ValueError("Results file must contain a 'draws' array.")

    draws = []
    seen_dates = set()
    for index, draw in enumerate(results_data["draws"], start=1):
        label = f"Draw {index}"
        if not isinstance(draw, dict):
            raise ValueError(f"{label} must be an object.")
        draw_date_text = draw.get("date")
        draw_date = parse_date(draw_date_text, f"{label} date")
        if draw_date_text in seen_dates:
            raise ValueError(f"Results contain duplicate draw date: {draw_date_text}.")
        seen_dates.add(draw_date_text)

        numbers = draw.get("numbers")
        if not isinstance(numbers, list):
            raise ValueError(f"{label} must contain a 'numbers' array.")
        main_max, powerball_max, _, _ = get_format(len(numbers), label)
        parsed_numbers, parsed_powerball = validate_line(
            numbers,
            draw.get("powerball"),
            label,
            len(numbers),
            main_max,
            powerball_max,
        )
        draws.append(
            {
                "date": draw_date_text,
                "numbers": parsed_numbers,
                "powerball": parsed_powerball,
            }
        )
    return draws


def prize_division(draw_main_count, main_matches, powerball_matched):
    division = DIVISION_PATTERNS[draw_main_count].get(
        (main_matches, powerball_matched)
    )
    return f"Division {division}" if division is not None else None


def check_tickets(tickets_data, draws):
    if not isinstance(tickets_data, dict) or not isinstance(
        tickets_data.get("tickets"), list
    ):
        raise ValueError("Ticket file must contain a 'tickets' array.")

    report = []
    draws_checked = 0
    for index, ticket in enumerate(tickets_data["tickets"], start=1):
        if not isinstance(ticket, dict):
            raise ValueError(f"Ticket {index} must be an object.")
        ticket_id = ticket.get("ticket_id") or f"ticket-{index}"
        label = f"Ticket {ticket_id}"
        purchase_date_text = ticket.get("purchase_date")
        purchase_date = parse_date(purchase_date_text, f"{label} purchase_date")
        numbers = ticket.get("numbers")
        if not isinstance(numbers, list):
            raise ValueError(f"{label} must contain a 'numbers' array.")

        main_count = len(numbers)
        main_max, powerball_max, draw_main_count, format_label = get_format(
            main_count, label
        )
        parsed_numbers, powerball = validate_line(
            numbers,
            ticket.get("powerball"),
            label,
            main_count,
            main_max,
            powerball_max,
            allow_powerhit=True,
        )
        powerhit = powerball == 99

        for draw in draws:
            if len(draw["numbers"]) != draw_main_count:
                continue
            draws_checked += 1
            main_matches = sum(number in draw["numbers"] for number in parsed_numbers)
            powerball_states = (
                (True, False)
                if powerhit
                else (powerball == draw["powerball"],)
            )
            if main_count == 8:
                combination_matches = [main_matches] * (8 - main_matches)
                if main_matches:
                    combination_matches += [main_matches - 1] * main_matches
            else:
                combination_matches = [main_matches]

            divisions = set()
            for combination_main_matches in combination_matches:
                for powerball_matched in powerball_states:
                    division = prize_division(
                        draw_main_count,
                        combination_main_matches,
                        powerball_matched,
                    )
                    if division:
                        divisions.add(division)

            if divisions:
                report.append(
                    {
                        "ticket_id": str(ticket_id),
                        "purchase_date": purchase_date_text,
                        "draw_date": draw["date"],
                        "format": format_label,
                        "draw_numbers": draw["numbers"],
                        "draw_powerball": draw["powerball"],
                        "purchased_numbers": parsed_numbers,
                        "purchased_powerball": powerball,
                        "main_numbers_matched": main_matches,
                        "powerhit": powerhit,
                        "divisions": sorted(
                            divisions,
                            key=lambda item: int(item.rsplit(" ", 1)[1]),
                        ),
                    }
                )

    return {
        "tickets_checked": len(tickets_data["tickets"]),
        "draws_checked": draws_checked,
        "results": report,
    }


def parse_draw_date(item_html, year, source_url):
    match = re.search(r"/numbers/(\d{4}-\d{2}-\d{2})", item_html)
    if match:
        draw_date_text = match.group(1)
    else:
        match = re.search(
            r'<span class="w-20[^"]*">(\d{1,2})\s+([A-Za-z]{3})',
            item_html,
        )
        if not match:
            raise ValueError(f"Could not parse a draw date from {source_url}.")
        try:
            draw_date_text = datetime.strptime(
                f"{match.group(1)} {match.group(2)} {year}", "%d %b %Y"
            ).date().isoformat()
        except ValueError as exc:
            raise ValueError(
                f"Could not parse draw date in {source_url}."
            ) from exc

    draw_date = parse_date(draw_date_text, "Draw date")
    if draw_date.year != year:
        raise ValueError(f"Unexpected draw date for {year}: {draw_date_text}")
    return draw_date_text


def parse_year_page(content, year, source_url):
    draws = []
    seen_dates = set()
    for item in LIST_ITEM_PATTERN.finditer(content):
        item_html = item.group(0)
        main_match = MAIN_NUMBERS_PATTERN.search(item_html)
        powerball_match = POWERBALL_PATTERN.search(item_html)
        if not main_match or not powerball_match:
            continue

        draw_date = parse_draw_date(item_html, year, source_url)
        main_text = re.sub(r"<[^>]+>", " ", main_match.group(1))
        main_text = html.unescape(main_text)
        numbers = [int(value) for value in re.findall(r"\d+", main_text)]
        main_max, powerball_max, _, format_label = get_format(
            len(numbers), f"Draw {draw_date}"
        )
        parsed_numbers, powerball = validate_line(
            numbers,
            int(powerball_match.group(1)),
            f"Draw {draw_date}",
            len(numbers),
            main_max,
            powerball_max,
        )
        if draw_date in seen_dates:
            raise ValueError(f"Duplicate draw date on source page: {draw_date}")
        seen_dates.add(draw_date)
        draws.append(
            {
                "date": draw_date,
                "numbers": parsed_numbers,
                "powerball": powerball,
                "format": format_label,
            }
        )
    return draws


def download_results(start_year, end_year, output_path):
    if not 1996 <= start_year <= 2026 or not 1996 <= end_year <= 2026:
        raise ValueError("Start and end years must be between 1996 and 2026.")
    if start_year > end_year:
        raise ValueError("Start year must be less than or equal to end year.")

    draws = []
    seen_dates = set()
    for year in range(start_year, end_year + 1):
        source_url = f"https://www.smartlottos.com/au/powerball/history/{year}"
        request = urllib.request.Request(
            source_url,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                charset = response.headers.get_content_charset() or "utf-8"
                content = response.read().decode(charset)
        except (urllib.error.URLError, UnicodeError) as exc:
            raise ValueError(f"Could not download {source_url}: {exc}") from exc

        year_draws = parse_year_page(content, year, source_url)
        if not year_draws:
            raise ValueError(f"No draws found on {source_url}.")
        for draw in year_draws:
            if draw["date"] in seen_dates:
                raise ValueError(f"Duplicate draw date in results: {draw['date']}")
            seen_dates.add(draw["date"])
        draws.extend(year_draws)
        print(f"Read {len(year_draws)} draws for {year}", file=sys.stderr)
        time.sleep(0.2)

    payload = {
        "source_template": "https://www.smartlottos.com/au/powerball/history/{year}",
        "start_year": start_year,
        "end_year": end_year,
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
        "draws": sorted(draws, key=lambda draw: draw["date"]),
    }
    output_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Saved {len(draws)} draws to {output_path}", file=sys.stderr)


def write_json_output(data, output_path):
    rendered = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    if output_path:
        output_path.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)


def main(argv=None):
    script_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        description="Download Powerball draw results or check purchased entries."
    )
    actions = parser.add_subparsers(dest="action", required=True)

    download_parser = actions.add_parser(
        "download", help="Download draw results for a year range."
    )
    download_parser.add_argument("--start-year", type=int, default=1996)
    download_parser.add_argument("--end-year", type=int, default=2026)
    download_parser.add_argument(
        "--output",
        type=Path,
        default=Path("powerball_results_1996-2026.json"),
        help="Path for the downloaded results JSON.",
    )

    check_parser = actions.add_parser(
        "check", help="Check tickets against all historical draws of the same format."
    )
    check_parser.add_argument(
        "--tickets",
        type=Path,
        default=script_dir / "purchased_numbers.json",
        help="Path to the purchased tickets JSON file.",
    )
    check_parser.add_argument(
        "--results",
        type=Path,
        default=script_dir / "powerball_results_1996-2026.json",
        help="Path to the historical draw results JSON file.",
    )
    check_parser.add_argument(
        "--output",
        type=Path,
        help="Write the report to this file instead of standard output.",
    )
    args = parser.parse_args(argv)

    try:
        if args.action == "download":
            download_results(args.start_year, args.end_year, args.output)
        else:
            tickets_data = read_json(args.tickets, "ticket")
            results_data = read_json(args.results, "results")
            report = check_tickets(tickets_data, load_draws(results_data))
            write_json_output(report, args.output)
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
