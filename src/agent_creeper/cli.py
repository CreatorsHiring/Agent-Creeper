import argparse
import asyncio
import json
from pathlib import Path

from .config import Config
from .services.batch_processor import batch
from .utils.logger import configure


def main():
    p = argparse.ArgumentParser(
        description="Research public company websites and checkpoint evidence to JSON."
    )
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--domains", nargs="+", help="Company domains in desired output order"
    )
    group.add_argument("--input", type=Path, help="JSON array of domains")
    p.add_argument(
        "--output",
        dest="output_file",
        help="Exact destination path (replaces existing file). Default: output/company_data_YYYYMMDD_HHMMSS.json",
    )
    p.add_argument("--model", dest="llm_model", help="LiteLLM provider/model")
    p.add_argument(
        "--max-pages",
        dest="max_pages_per_domain",
        type=int,
        help="Page budget per company",
    )
    p.add_argument(
        "--max-searches",
        dest="max_search_requests",
        type=int,
        help="Search budget per company, zero disables",
    )
    p.add_argument(
        "--log-level", type=str.upper, help="DEBUG, INFO, WARNING, ERROR or CRITICAL"
    )
    args = p.parse_args()
    try:
        cfg = Config.load(**vars(args))
        domains = args.domains or json.loads(args.input.read_text(encoding="utf-8-sig"))
        if (
            not isinstance(domains, list)
            or not domains
            or not all(isinstance(v, str) for v in domains)
        ):
            p.error("Expected a nonempty JSON array of strings")
        if (
            args.input
            and cfg.output_file
            and args.input.resolve() == Path(cfg.output_file).resolve()
        ):
            p.error("Choose a separate output file")
    except OSError, ValueError:
        p.error("Check input JSON, model, log level and numeric limits")
    configure(cfg.log_level)
    try:
        print(asyncio.run(batch(domains, cfg)))
    except OSError, ExceptionGroup:
        p.error("Batch failed. Check output permissions and destination.")
