# Data layer: sources, keys and network access

Status: the request shapes in `datalayer/sources/` were written in a cloud session
that could not reach any of the six sources (its network policy refused every
source host and their documentation pages). They were then checked from GitHub
Actions by the `live-smoke` workflow, which fetches every registered series on
each PR that touches the data layer and prints what came back (dimensions and
codes, not values). Series codes for StatFin, OECD and IMF were taken from those
probe runs. A series stays `verified = false` until a human has reviewed it.

| source    | module                  | base URL in code                                              | key (env var)                        |
|-----------|-------------------------|---------------------------------------------------------------|--------------------------------------|
| statfin   | `sources/statfin.py`    | `https://pxdata.stat.fi/PxWeb/api/v1/en/StatFin/`             | none used                            |
| eurostat  | `sources/eurostat.py`   | `https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/` | none used                   |
| oecd      | `sources/oecd.py`       | `https://sdmx.oecd.org/public/rest/`                          | none used                            |
| imf       | `sources/imf.py`        | `https://api.imf.org/external/sdmx/2.1/`                      | `IMF_API_KEY`, sent if set           |
| comtrade  | `sources/comtrade.py`   | `https://comtradeapi.un.org/`                                 | `COMTRADE_API_KEY`; without it the public preview route is used, which takes one period, so multi-year requests are SKIPPED |
| wto       | `sources/wto.py`        | `https://api.wto.org/timeseries/v1/`                          | `WTO_API_KEY`, required (fetch is SKIPPED without it) |
| tulli     | `sources/tulli.py`      | `https://uljas.tulli.fi/uljas/graph/api.aspx` (Customs Uljas) | none used                            |
| unido     | `sources/unido.py`      | `https://stat.unido.org/portal/` (UNIDO Statistics Portal API) | none used                    |
| cpb       | `sources/cpb.py`        | `https://www.cpb.nl/en`, then links to the World Trade Monitor spreadsheet | none used               |
| bis       | `sources/bis.py`        | `https://stats.bis.org/api/v1/` (SDMX-CSV) and `https://www.bis.org/statistics/eer/weights{b,n}.xlsx` | none used |
| vero      | `sources/vero.py`       | `https://vero2.stat.fi/PXWeb/api/v1/fi/Vero/` (Tax Administration PxWeb) | none used |
| cepii     | `sources/cepii.py`      | file URLs under `https://www.cepii.fr/DATA_DOWNLOAD/` | none used |
| restricted | `sources/restricted.py` | private repo `pohjanlaakso/research-sources` via `api.github.com` (licensed files; see below) | `RESEARCH_SOURCES_TOKEN` |
| nyfed     | `sources/nyfed.py`      | GSCPI file under `https://www.newyorkfed.org/medialibrary/research/interactives/gscpi/downloads/` (legacy .xls despite its .xlsx name) | none used |
| ecb       | `sources/ecb.py`        | `https://data-api.ecb.europa.eu/service/data/` (SDMX-CSV; Survey of Professional Forecasters) | none used |

Which series serve which monitor indicator, and the quirks of Uljas and CPB:
[trade-monitor.md](trade-monitor.md).

## API keys

Never paste a key into a chat, a note or a commit. Put keys in:
- GitHub: repository secrets `COMTRADE_API_KEY`, `WTO_API_KEY` (and `IMF_API_KEY`
  if the IMF API turns out to need one). The live-smoke workflow reads them.
- Cloud environment: environment variables with the same names, in the
  environment settings on claude.ai/code.
- Local: a `.env` file (git-ignored) or your shell.

## Cloud environment network allowlist

For a cloud session to fetch and to read source documentation, allow these hosts
in the environment's network settings:

```
pxdata.stat.fi  stat.fi  www.stat.fi
ec.europa.eu
sdmx.oecd.org  www.oecd.org
api.imf.org  data.imf.org
comtradeapi.un.org  comtradeplus.un.org  comtradedeveloper.un.org
api.wto.org  apiportal.wto.org  stats.wto.org
uljas.tulli.fi  tilastot.tulli.fi
www.cpb.nl  cpb.nl
stat.unido.org
stats.bis.org  www.bis.org  data.bis.org
vero2.stat.fi  www.vero.fi
www.cepii.fr
www.newyorkfed.org
pypi.org  files.pythonhosted.org      # for the setup script's pip install
```

Setup script for the environment: `bash scripts/cloud_setup.sh`.

## Adding a series

1. Add a `[series.<ID>]` block to `data/series.toml` (empty `vintage`/`sha256`,
   `verified = false`).
2. `python -m datalayer.fetch <ID> --dry-run` to see the request,
   then `python -m datalayer.fetch <ID>`.
3. Human: review the payload in `data/incoming/`, then
   `python scripts/promote_incoming.py <file> --pin`, set `verified = true`, open a PR.
4. In analysis code: `df = datalayer.load("<ID>")`, compute, then
   `datalayer.record("<result_id>", value, series_id="<ID>", transform=..., period=...,
   produced_by="analysis/<script>.py")`.

## Licensed (restricted) series

A licensed file, such as Tatu's Macrobond export of the Baltic Dry Index, may not be
redistributed, and this repository is public. Such a series has source `restricted`:

- the file is committed to the private repo `pohjanlaakso/research-sources` (its merge is
  the human sign-off), under `data/<vendor>/<name>/<delivery date>.<ext>`;
- `data/series.toml` here pins its path, vintage (delivery date) and sha256;
- `python -m datalayer.restricted --all` downloads it through the GitHub API into
  `data/restricted/<ID>/` (git-ignored) and keeps it only if the sha256 matches the pin;
- `datalayer.load()` reads it from there; `datalayer.fetch` skips it, so it never reaches
  `data/incoming/` or `data/raw/`.

Restricted series are read in Claude Code sessions only: this public repo's CI holds no
token for the private repo (code on a PR branch could otherwise print licensed values into
public Actions logs), and the CI load test skips them. Token: `RESEARCH_SOURCES_TOKEN`, else
`GH_TOKEN`/`GITHUB_TOKEN` or a signed-in `gh` CLI. Forecasts made with a
restricted series may be published in their round's forecast log; the series' values may
not, and `datalayer.record()` refuses restricted series (results.json is recomputed in CI,
which cannot read them).
