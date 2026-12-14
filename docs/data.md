# Local statistics database

`scripts/make_stats_db.py` writes `data/stats.duckdb` with one table, `synthetic_country_stats`
(country, year 2015–2024, population in millions, GDP in billion EUR, renewable energy share).

**The data is synthetic.** The countries are fictional and the figures come from a seeded random
generator (seed 42). Licence: written for this project, same licence as the code. The `sql_query`
tool labels every result "SYNTHETIC data, not real-world figures", so reports cannot pass it off as fact.

Swapping in a real, openly licensed dataset would mean downloading from a source outside the
allowed list (Wikipedia, arXiv), which needs the project owner's approval first.
