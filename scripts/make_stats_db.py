"""Create the local DuckDB statistics database.

The data is SYNTHETIC: fictional countries with seeded random figures, written for this project.
It exists to exercise the sql_query tool, not to answer real-world questions. See docs/data.md.
"""
import random
import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agent import config  # noqa: E402

COUNTRIES = ["Avalia", "Borunda", "Cestria", "Dravonia", "Elmara", "Fenlund", "Galvorn", "Hestia"]


def build(path: Path) -> None:
    rng = random.Random(42)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    con = duckdb.connect(str(path))
    con.execute("""create table synthetic_country_stats (
        country varchar, year integer, population_millions double,
        gdp_billion_eur double, renewable_energy_share double)""")
    for country in COUNTRIES:
        pop, gdp, ren = rng.uniform(2, 80), rng.uniform(20, 2000), rng.uniform(0.05, 0.6)
        for year in range(2015, 2025):
            con.execute("insert into synthetic_country_stats values (?, ?, ?, ?, ?)",
                        [country, year, round(pop, 2), round(gdp, 1), round(ren, 3)])
            pop *= rng.uniform(0.99, 1.02); gdp *= rng.uniform(0.97, 1.05); ren = min(0.95, ren + rng.uniform(0, 0.03))
    con.close()


if __name__ == "__main__":
    build(config.DUCKDB_PATH)
    print(f"wrote {config.DUCKDB_PATH}")
