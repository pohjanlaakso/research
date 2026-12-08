# Finland foreign-trade monitor: indicators and sources

What the monitor tracks, which registered series (`data/series.toml`) carries each
indicator, and what is not available. Every code below was read from the source's own
metadata by a live-smoke probe run in GitHub Actions (cloud sessions cannot reach the
source hosts). Nothing here is a data value.

Many series are **panels**: one payload holds several codes. Filter the dimension columns
named in the series' description before using a value.

## World trade

| indicator | series | source, code |
|---|---|---|
| World merchandise trade volume, monthly (world, regions, imports/exports) | `WORLD_CPB_WTM_M` | CPB World Trade Monitor spreadsheet, sheet `trade_out`, codes `*_qnmi_sn` (e.g. `tgz_w1_qnmi_sn` world trade) |
| World merchandise trade prices, monthly | `WORLD_CPB_WTM_M` | same sheet, codes `*_pdmi_sn`; commodity prices `hfl_w1_pdmi_nn` (fuels), `hpr_w1_pdmi_nn` (non-fuel) |
| World industrial production, monthly | `WORLD_CPB_WTM_M` | sheet `inpro_out`, codes `ipz_*` |
| World merchandise exports, value, quarterly | `WORLD_WTO_MERCH_EXP_Q` | WTO `ITS_MTV_QX`, reporter 000 |
| World commercial services exports / imports by sector, annual | `WORLD_WTO_SERV_EXP_A`, `WORLD_WTO_SERV_IMP_A` | WTO `ITS_CS_AX6` / `ITS_CS_AM6`, reporter 000, partner 000 |

**Not available: world services trade, quarterly.** WTO's quarterly services indicator
(`ITS_CS_QX`) has no world aggregate: reporter 000 answers HTTP 204, and a probe of all
reporters returned individual economies only. UNCTAD's quarterly services estimates are
not wired in yet (no fetcher, endpoint unverified). Until then the world services series
is annual.

## Finland: totals, volumes and prices

| indicator | series | source, code |
|---|---|---|
| Exports / imports of goods and services, goods, services: current prices and volumes (ref. year 2015), NSA and SA, quarterly | `FI_QNA_EXP_Q`, `FI_QNA_IMP_Q` | StatFin 132h, transactions P6K/P61K/P62K and P7R/P71R/P72R; contents `tasmcp`, `kausitcp`, `tasmvv2015`, `kausitvv2015` |
| Implicit export / import deflators (goods, services) | derived | current prices / volume, from the two series above |
| Export and import price indices, total, monthly (2021=100) | `FI_PRICE_EXPIMP_M` | StatFin 13m8, index series 4 (export) and 5 (import), CPA `SSS` |
| Export and import price indices by product, monthly, latest 72 months | `FI_PRICE_EXPIMP_CPA_M` | StatFin 13m8, all CPA codes |
| Goods unit value and volume indices, by CPA product group, monthly | `FI_TULLI_IDX_EXP_M`, `FI_TULLI_IDX_IMP_M` (+ `_HIST_M`) | Customs Uljas `ULJAS_INDEKSIT`, index type 1 unit value, 2 volume |
| Goods and services exports / imports, total, quarterly | `FI_STATFIN_EXP_GS_Q`, `FI_STATFIN_IMP_GS_Q` | StatFin 12gq |
| Goods and services by BoP item (G, S, SA..SL), quarterly | `FI_TRADE_GS_ITEM_Q` | StatFin 12gq |
| Services by detailed item (61 EBOPS items), annual | `FI_SERV_ITEM_A` | StatFin 12gr |
| Finland's services exports by sector in USD, quarterly (for cross-country comparison) | `FI_WTO_SERV_EXP_Q` | WTO `ITS_CS_QX`, reporter 246 |

**Terms of trade** is derived, three ways, each labelled by its basis:
- goods and services, national accounts: export deflator / import deflator x 100 (QNA);
- price indices: export price index / import price index x 100 (`FI_PRICE_EXPIMP_M`);
- goods, customs: export unit value / import unit value x 100 (`FI_TULLI_IDX_*`).

The probes found no published terms-of-trade series in these sources, so none is
registered. The ratio is computed in analysis code from the observed series and recorded
with a `transform` that names the ratio and its basis.

## Finland: trade balance and current account

| indicator | series | source, code |
|---|---|---|
| Current account, goods, services, goods and services, primary and secondary income, capital account: credit, debit, net, monthly | `FI_BOP_CA_M` | StatFin 12gf (balance of payments), items CA, G, S, GS, IN1, IN2, KA; contents C, mata-D, mata-B |
| Trade balance, BoP basis (goods and services, net) | `FI_BOP_CA_M` | item GS, contents mata-B |
| Current account, exports and imports in relation to GDP, quarterly | `FI_BOP_IND_GDP_Q` | StatFin 12gp |
| Goods trade balance, customs basis, monthly, long history | derived | exports minus imports in `FI_TULLI_SITC1_*`, product total `0-9` |
| Goods trade balance by country, latest 36 months | `FI_TULLI_TB_M` | Uljas `ULJAS_KAUPPATASE`, indicators V1 imports, V5 exports, V9 balance; Country `AA` = total |

The Bank of Finland open-data API is not used: the balance of payments for Finland is
published by Statistics Finland (StatFin folder `mata`), which is what is registered.

## Finland: flows by industry and product

| indicator | series | source, code |
|---|---|---|
| Goods by SITC section 0-9, imports / exports, monthly | `FI_TULLI_SITC1_M`, `FI_TULLI_SITC1_HIST_M` | Uljas `ULJAS_SITC` / `ULJAS_SITC2`, Flow 1 imports (country of origin), 2 exports |
| Goods by Customs' 54 SITC product groups (forest industry products 24+25+63+64, metals 67+68+69, machinery, electrical equipment, vehicles, ...) | `FI_TULLI_SITCGRP_M`, `FI_TULLI_SITCGRP_HIST_M` | Uljas "SITC Products" |
| Goods by CN chapter (HS 2-digit), monthly | `FI_TULLI_CN2_M`, `FI_TULLI_CN2_HIST_M` | Uljas `ULJAS_CN` / `ULJAS_CN2` |
| Services by type | `FI_TRADE_GS_ITEM_Q`, `FI_SERV_ITEM_A` | StatFin 12gq / 12gr |
| Prices by product | `FI_PRICE_EXPIMP_CPA_M`, `FI_TULLI_IDX_*` | StatFin 13m8, Uljas indices by CPA |

**Key industries are not hard-coded.** Which product groups and service items count as
Finland's main export and import industries is to be computed from these series (shares
of the latest full year), not chosen from memory. The first analysis note does that and
fixes the list for the monitor.

## Industrial production (for trade estimation)

| indicator | series | source, code |
|---|---|---|
| Industrial production by ISIC Rev.4 activity (mining, total manufacturing, manufacturing divisions 10-33, energy, water), monthly, 2020=100, seasonally adjusted | `<ISO3>_UNIDO_IIP_SA_M` for FIN, DEU, SWE, USA, NLD, CHN, NOR, POL, GBR | UNIDO IIP (dataset id 179), variable 53 |
| Same for Finland, not seasonally adjusted | `FIN_UNIDO_IIP_NSA_M` | variable 52 |
| World and regional industrial production, monthly | `WORLD_CPB_WTM_M` | CPB, sheet `inpro_out`, codes `ipz_*` |

Partners are the union of Finland's top 7 export and top 7 import partners in 2025,
computed from `FI_TULLI_TB_M` (vintage 2026-12-08). Rerun that ranking when the
partner list needs updating.

**Not available from UNIDO: world or regional aggregates of the monthly IIP.** The API's
country groups (`latestTrends/unidoGroups`, `regions`, `economicGroups`) all report
`hasData: false`, and `latestTrends/getData` for WOR, WLD, 000 and IND_ returns an empty
list. CPB's World Trade Monitor is the monthly world series.

**Monthly manufacturing trade (UNIDO MMTD).** Dataset `MMTD` (id 178, "Monthly MTD",
from 2000-01) has exports and imports of total goods (`X_T`, `M_T`), manufactured goods
(`X_Manuf`, `M_Manuf`) and medium- and high-tech manufactures (`X_MHT`, `M_MHT`), as
original (52) and seasonally adjusted (53) data, for 87 countries.

| indicator | series | source, code |
|---|---|---|
| Total, manufactured and MHT manufactured exports and imports, monthly, SA | `<ISO3>_UNIDO_MTD_SA_M` for the same nine countries | UNIDO MMTD, variable 53 |
| Same for Finland, not seasonally adjusted | `FIN_UNIDO_MTD_NSA_M` | variable 52 |

Starts differ by country in the live fetch of 2026-12-08: most from 2002-01, Norway from
2000-01, the UK from 2012-01, the US from 2013-01, China from 2015-01. **Unit: current US dollars.** The API rows carry no unit and
`getVariableMetadata/178/246/{52,53}` returns an empty list; UNIDO's database
description of MMTD (text supplied by Tatu, 2026-12-08) says the database "provides
historical time series in current US dollars (USD)", published unadjusted and seasonally
adjusted, with UNIDO doing TRAMO/SEATS (JDemetra+) adjustment where national SA data are
missing. The scale (dollars, thousands, millions) is not stated: check it against another
source before using levels. Growth rates and shares do not depend on it. MMTD lists no country groups, so there is no world aggregate; CPB's
monitor is the monthly world trade series (all goods).

Other monthly manufacturing trade sources, if needed: Customs SITC 5-8 for Finland
(`FI_TULLI_SITC1_*`, in EUR) and UN Comtrade monthly by SITC for partners (not registered).

## Source quirks (seen in the live probes)

- **Uljas (Customs)**: `https://uljas.tulli.fi/uljas/graph/api.aspx`, GET, no key.
  Query types `stats`, `dims`, `class`, `data`; data as `konv=json-stat`. Dimensions are
  addressed by their **labels** (`Time period`, `Flow`, `Indicators`, `Continents and
  groups`, ...), several codes joined with a double quote (`Flow=1"2`). A dimension can
  have several alternative classifications (e.g. Country / Continents and groups /
  Countries hierarchy); pick one per request. Totals: a product total's code is the
  empty string, reached with `=ALL`; SITC1 also has an explicit total `0-9`; all
  countries together is `00` in "Continents and groups".
- **Uljas cubes are split**: `ULJAS_<X>` holds only the latest months (21 months in
  2026-12), `ULJAS_<X>2` the earlier final years (from 2002 for SITC). Register both and
  splice on period; the current cube revises its months, the older one changes at the
  annual finalisation.
- **Uljas time order**: `Time period` codes (YYYYMM) are listed newest first, so
  `=FIRST n` is the latest n months and `=LAST n` the oldest. Periods are stored as
  published (`202609`), unlike StatFin (`2026M09`) and CPB (`2026-09`).
- **Uljas trade balance cube**: the all-countries total is Country code `AA` (it sums
  to half of each indicator's total over all codes). Drop `AA` before computing
  partner shares.
- **Uljas size cap**: 50,000 cells per request; larger requests answer HTTP 500 with an
  HTML error page (CN chapters x all months of `ULJAS_CN2` did). Cut the time span.
- **Uljas vintage**: the payload carries no release date that the fetcher reads, so the
  vintage is the retrieval date. The `stats` listing has an update time per cube
  (`utime`).
- **CPB**: the spreadsheet's file name changes with every release
  (`.../CPB-world-trade-monitor-<month>-<year>.xlsx`), and `/en/world-trade-monitor`
  and `/en/worldtrademonitor` answer 404. The fetcher starts at `https://www.cpb.nl/en`,
  follows the first link matching `trade-?monitor`, then the first `.xlsx` link. The
  workbook's "modified" property is not the release date, so the vintage is the
  retrieval date; the release month is in the file URL, kept in the `.meta.json`.
  The workbook's stored sheet size is wrong (`A1`), so the reader resets it before
  reading rows.
- **StatFin**: whole-table POSTs are refused (HTTP 403); select codes. `filter = "top"`
  with `["72"]` takes the latest 72 periods. Table 132h's volumes are at reference year
  2015 prices (`*vv2015`).
- **WTO**: quarterly services (`ITS_CS_QX`) have no world aggregate (HTTP 204); annual
  (`ITS_CS_AX6`/`AM6`) do. Values in USD million (`USM`).
- **UNIDO**: `https://stat.unido.org/portal/...`, no key. The OpenAPI description is at
  `portal/v3/api-docs`; the human API guide page sits behind a bot challenge (HTTP 403)
  even from Actions, the API itself does not. `dataset/getDataset/IIP` gives metadata
  (id 179; periods mix years, months `YYYY Mmm` and quarters `YYYY Qn`; variables 52
  original, 53 seasonally adjusted, base 2020; 28 activities; 177 countries, M49 codes).
  `dataset/getData` (POST) rejects null fields: `activityCodes`, `periods` and
  `variableCode` are required, one country per request. Data come back as
  `{"data": [{"p": period, "a": activity, "v": value}]}`. Dataset ids that work: `IIP`
  (179), `MMTD` (178), `CIP` (165). Ids that answer HTTP 500 "No data found": MIIP,
  MONTHLY_IIP, IIPM, QIIP, IIP2DIGIT. The
  SDMX endpoints (`portal/sdmx/...`) refuse a JSON Accept header (HTTP 400) and are not
  used.
