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
| Demand components for the import equations: private and public consumption, gross fixed capital formation, change in inventories, domestic total demand, GDP; current prices and volumes, NSA and SA, quarterly | `FI_QNA_DEMAND_Q` | StatFin 132h, transactions P3KS14_S15, P3KS13, P51K, P52K, USEX, B1GMH; same contents |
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

## Exchange rates (BIS)

| indicator | series | source, code |
|---|---|---|
| Finland's nominal and real (CPI-based) effective exchange rate, broad (64 economies) and narrow (27 economies) baskets, monthly averages, 2020 = 100 | `FI_BIS_EER_M` | BIS `WS_EER`, key `M.N+R.B+N.FI` |
| Same for the partners and the euro area (DE SE US NL CN NO PL GB XM) | `PARTNERS_BIS_EER_M` | BIS `WS_EER`; China has the broad basket only |
| Trade weights behind the indices: weight of each partner in each economy's EER, per three-year trade period | `BIS_EER_WEIGHTS_BROAD`, `BIS_EER_WEIGHTS_NARROW` | `weightsb.xlsx` (periods 1993_1995 to 2020_2022), `weightsn.xlsx` (1990_1992 to 2020_2022) |

`WS_EER` dimensions: `FREQ` (D, M), `EER_TYPE` (N nominal, R real), `EER_BASKET` (B
broad, N narrow), `REF_AREA`. `UNIT_MEASURE` 882 is "Index, 2020 = 100" in the
`CL_BIS_UNIT` codelist. The fetch of 2026-12-08 covers 1964-01 to 2026-10 across all
type and basket combinations together; filter EER_TYPE and EER_BASKET and check each one's start before use.
In the weight files the
partner codes are in the "In the EER for:" row and the economy code is column B; the
euro area (XM) is one entity in the indices of non-euro economies (note in the files).
The SDMX-CSV and the workbooks carry no release date, so the vintage is the retrieval
date. A daily series (`FREQ` D) and a bulk file (`data.bis.org/static/bulk/WS_EER_csv_flat.zip`)
exist but are not registered.

## Container throughput (RWI/ISL): not available as data

The RWI/ISL Container Throughput Index is published monthly as a press release on
isl.org (`/en/services/rwiisl-container-throughput-index-<MMYY>`) and rwi-essen.de,
with the chart as a JPG image. Probes of the ISL index page, the release pages, ISL's
downloads page and its data-services page found no spreadsheet, CSV or API link; ISL
sells data through its webshop (`shop.isl.org`). Nothing is registered: scraping
numbers out of release text or a chart image is not a reliable source. It needs either
an ISL data subscription or another publisher of the series.

## Input-output structure (Eurostat and Statistics Finland)

Eurostat ESA supply, use and input-output tables for Finland, EUR million at current
prices, from 2010 (Finland's latest year in the 2026-12-08 fetch: 2023):

| table | series | dataset | trade content |
|---|---|---|---|
| Supply table | `FI_NAIO_SUPPLY_A` | `naio_10_cp15` | imports by CPA product: `ind_impv` `P7` (and `P7_B0`/`P7_D0`/`P7_U2`/`P7_U3` splits) |
| Use table, purchasers' prices | `FI_NAIO_USE_PP_A` | `naio_10_cp16` | exports by CPA product: `ind_use` `P6` (and splits) |
| Use table, basic prices | `FI_NAIO_USE_BP_TOTAL_A`, `FI_NAIO_USE_BP_IMP_A` | `naio_10_cp1610` | imported intermediate and final use by industry (`stk_flow` IMP) |
| Symmetric IOT, industry by industry | `FI_NAIO_IOT_IXI_TOTAL_A`, `FI_NAIO_IOT_IXI_IMP_A` | `naio_10_cp1750` | import content; exports as a final-use column |

The use table at basic prices and the IOT are split by `stk_flow` because the whole
table for Finland answered HTTP 413 ("ASYNCHRONOUS_RESPONSE") on 2026-12-08; domestic =
TOTAL minus IMP. **Finland is not in the product-by-product IOT** (`naio_10_cp1700`):
the probe found no Finnish rows.

FIGARO (EU inter-country tables) applications for Finland, 2010-2024, published
2026-07-20: exports by industry and importing country (`FI_FIGARO_EXP_IND_A`,
`naio_10_fgte`), imports by industry and exporting country (`FI_FIGARO_IMP_IND_A`,
`naio_10_fgti`), domestic value added in exports (`FI_FIGARO_DVA_EXP_A`, `naio_10_fgdm`)
and global value chain participation (`FI_FIGARO_GVC_A`, `naio_10_fggvcm`). The first
three carry two units (`MIO_EUR`, `PC_GRSEXP`): filter `unit`. The full FIGARO matrices
(`naio_10_fcp_*`) are not registered.

Statistics Finland's own tables (StatFin folder `pt`), 2021-2023 (Leontief inverse
2021-2022), last updated 2025-12-18 (2024-12-18 for the inverse):

| table | series | trade content |
|---|---|---|
| Supply table at basic prices (14yh) | `FI_PT_SUPPLY_A` | `P7R_CIF` imports cif, `P7RS21`/`P7RS22` intra/extra-EU |
| Use table at purchasers' prices (14yg) | `FI_PT_USE_PP_A` | `P6K` exports, `P6KS21`/`P6KS22` intra/extra-EU |
| Use table at basic prices (14ym) | `FI_PT_USE_BP_A` | |
| Input-output table at basic prices (14yn) | `FI_PT_IOT_A` | rows `P1_USE` domestic and `P7_USE` imported products |
| Use table for imports at basic prices (14yp) | `FI_PT_USE_IMP_A` | imported products by using industry and final use |
| Input coefficients for production (14yq) | `FI_PT_COEF_A` | row `P7_USE` = import coefficient |
| Leontief inverse matrix (14yt) | `FI_PT_LEONTIEF_A` | |

`contentscode` is `pt-cp` (current prices) everywhere, plus `pt-fp` (previous year's
prices) in 14yh and 14yg. StatFin labels `pt-cp` "Current prices, millions of euro" in
14yq and 14yt as well, although those cells are coefficients. A whole-table request
with `filter = "all"` on every variable works for these tables (they are small).
Tables 14yr (labour input) and 14ys (price components) are not registered.

## Tax Administration (Verohallinto) statistics

The Tax Administration's PxWeb database (`vero2.stat.fi/PXWeb/api/v1/fi/Vero/`, source
`vero`) has eight folders: business income tax, personal income tax, property tax,
car tax, tax revenue development (`Verotulojen_kehitys`), VAT (`Arvonlisavero`), excise
duties (`Valmistevero`) and monthly earnings under withholding (`Tulorekisteri`). The
monthly VAT and tax-receipt tables are the trade-related ones:

| indicator | series | table, codes |
|---|---|---|
| VAT on goods purchases from other EU countries, on services purchases from other EU countries, and on imports of goods from outside the EU; gross, deductible and net VAT; monthly by tax period, from 2011M01 | `FI_VERO_VAT_M` | `Arvonlisavero/alv_101.px`, Muuttuja `alv_vero_tavara_eu`, `alv_vero_palvelu_eu`, `alv_vero_tavara_eu_ulkop` (+ 9 other items), Ilmoitusjakso `Y` (all filers), Tiedot `Arvo` |
| Same items by industry (total, sections, manufacturing divisions 10-33), from 2018M01 | `FI_VERO_VAT_IND_M` | `Arvonlisavero/alv_103.px`, Toimiala `SSS` = total |
| Tax receipts and refunds, all taxes, VAT and excise, by month of receipt, from 2011M01 | `FI_VERO_RECEIPTS_M` | `Verotulojen_kehitys/010_verotall_tau_101.px`, Verolaji `0`/`300`/`600`, Muuttuja `brutto`/`palautus`/`netto` |
| VAT receipts and refunds by industry, by month of receipt, from 2011M01 | `FI_VERO_VAT_RECEIPTS_IND_M` | `Verotulojen_kehitys/010_verottol_tau_101.px`, Toimiala `SSSSS` = total, `Z` = personal customers |

Units are EUR million (Tiedot `Arvo`). The tables also publish cumulative values, year-on-
year changes, shares and (VAT tables) counts of filers (`Lkm`); those are not registered.
The receipts tables have a tax-year dimension; the series take all tax years together
(`YYYY`). Periods are `YYYYMmm` as in StatFin. The JSON-stat `updated` field is the
vintage (`2026-11-19` for `alv_101` in the probe of 2026-12-08).

**Not available: export-side VAT items.** The VAT tables publish VAT payable on imports
and intra-EU purchases, not the value of zero-rated sales, exports or intra-EU sales of
goods and services, although those are fields of the VAT return. No other Vero PxWeb
table has them. Refunds (`palautus`) in the receipts tables are all VAT refunds, not
only those to exporters; any use of them as an export indicator is an interpretation to
be tested, not something the table states.

Not registered: excise-duty tables (`Valmistevero/vvt_010.px` from 2021M01,
`valmistevero_010.px` 2004M01-2020M12, by product, quantities and euros) and the monthly
earnings tables (`Tulorekisteri/trt_*`, from 2020M01). Corporate income tax tables are
annual by tax year.

## CEPII databases

CEPII (www.cepii.fr) publishes its databases as downloadable files from each database's
page (`/CEPII/en/bdd_modele/bdd_modele_item.asp?id=<n>`); there is no query API. The
index page links 32 entries (databases, models and profiles). Licences and file sizes below are from the database pages
and from HTTP HEAD requests in the live-smoke probes of 2026-12-08.

| database | content | licence (as stated on its page) | file | status |
|---|---|---|---|---|
| Trade-Volume (id 42) | world merchandise trade by production stage, value, price and volume indices, annual 2000-2023, version 202507 | Etalab 2.0 | zip, 3,973 bytes | **registered**: `WORLD_CEPII_TRADE_VOLUME_A` |
| BACI (id 37) | bilateral trade by HS6 product, 200 countries, annual, version 202601 (HS92 1995-2024 ... HS22 2022-2024) | Etalab 2.0 | HS92 zip 2.4 GB, HS17 zip 0.79 GB, HS22 zip 0.30 GB | not registered: too large to store whole; storage of Finland rows awaits Tatu's decision |
| Gravity (id 8) | gravity variables and bilateral trade, country pairs, 1948-2020, version 202211 | Etalab 2.0 | csv zip 0.21 GB | not registered: ends 2020; same storage question |
| TradeProd (id 5) | trade, production and protection, 9 industrial sectors, 168 countries, version 202606 | Etalab 2.0 | zips (the 202201 version is 82 MB) | not registered: same storage question |
| CHELEM (id 17) | trade (CHELEM, GTAP, ISIC categories), GDP, balance of payments, version February 2025 (also on DBnomics) | none stated on the page | 2022 trade CSV 4.6 GB; 2025 version as zips | not registered: large; a DBnomics query for Finland could be an alternative (not probed) |
| IntenSE (id 43) | monthly geopolitical tone and intensity from news (GDELT), unilateral and bilateral, 2015-03 to 2025-07 | Creative Commons BY-SA | zip 14 MB (bilateral CSV 118 MB unzipped) | not registered: same storage question |
| GeoDep (id 41) | HS6 import and export dependencies, all countries, 2024 | Creative Commons BY-NC-SA | CSVs 40 MB and 77 MB | not registered: one year; same storage question |
| U.S. Import Tariffs 2025-2026 (id 44) | US applied tariff AVEs by HS6 and origin, by date in force | Creative Commons BY-NC 4.0 | zip 175 MB (CSV 2.1 GB) | not registered: same storage question |
| Product Level Trade Elasticities, ProTEE (id 35) | HS6 trade (tariff) elasticities | Etalab 2.0 | CSV 111 KB | not registered: a cross-section of model parameters, not a time series; to be discussed with the modelling choices |
| Trade Unit Values (id 2), WTFC (id 29) | HS6 unit values, flow types, last update May 2021 | Etalab 2.0 | zips about 0.7 GB each | not registered: not updated since 2021 |
| MAcMap-HS6 (id 12) | applied tariffs, HS6, years 2001-2019 | Creative Commons BY-NC-SA | zips | not registered: no recent years |
| EQCHANGE (id 34) | effective and equilibrium exchange rates, 1973-2020 | Etalab 2.0 | download link answered HTTP 404 | not available |
| others | EconMap/MaGE (long-run GDP projections), Language, GeoDist, TRADHIST, Market Potentials, RCA, Network Trade, NTM-MAP, AVEs-Services, FDIMap, ProdComp, RPROD, TradePrices, Export Sophistication, French long series, country and region profiles | various | | not registered: static, historical or not trade-flow data; BIS EER covers exchange rates |

`WORLD_CEPII_TRADE_VOLUME_A` is a panel of two CSVs (`member`): the world aggregate and
the five production stages (`production_stage`). `value` is the volume index; the
value in thousand current USD, the price index and the value index are in their own
columns. CEPII's file names carry the version, so a new release means a new URL in
`data/series.toml`.

## Round-two nowcasting indicators (registered 2026-12-11, not yet promoted)

Monthly indicators (nine series) for the bridge equations (A1) and the mixed-frequency factor model
(A2), all on sources already in use. Found with a temporary probe job; registered
without a pinned vintage, so `datalayer.load()` refuses them until Tatu promotes a
fetched vintage. Flagged for his review.

| Series | Source table | Why |
|---|---|---|
| `FI_STATFIN_NEW_ORDERS_M` | StatFin `teul/14mi` | New manufacturing orders (paper, chemicals, metal): a lead on goods exports. From 2005 |
| `FI_STATFIN_TURNOVER_IND_M` | StatFin `tlv/14ms` | Export turnover of industry, monthly from 1995: closest monthly proxy for goods exports at current prices |
| `FI_STATFIN_IP_M` | StatFin `ttvi/14mh` | Industrial output volume: supply side of goods exports |
| `FI_STATFIN_SEA_TRANSPORT_M` | StatFin `uvliik/12is` | Tonnes shipped abroad and received by sea, by commodity group. From 2016 only (short for estimation) |
| `FI_STATFIN_CONTAINERS_M` | StatFin `uvliik/12iy` | Container traffic in TEU, a stand-in for the unavailable RWI/ISL index for Finland. From 2016 |
| `FI_EUROSTAT_BS_INDUSTRY_M` | Eurostat `ei_bsin_m_r2` | EU business survey: export order books, order books, production expectations, confidence. Published before the hard data |
| `FI_EUROSTAT_TURNOVER_NDOM_M` | Eurostat `sts_intvnd_m` | Non-domestic turnover split into euro area and outside it |
| `PARTNERS_EUROSTAT_BS_INDUSTRY_M` | Eurostat `ei_bsin_m_r2` | The same survey for Germany, Sweden, the Netherlands, Poland and the euro area: confidence, export orders and production expectations as a lead on foreign demand |
| `PARTNERS_OECD_CLI_M` | OECD `DF_CLI` 4.1 | Composite leading indicators for the eight top partners, Finland and the G20, including China and the US, which the EU survey does not cover |
| `WORLD_IMF_COMMODITY_INDEX_M` | IMF `PCPS` 9.0.0 | World commodity price indices (all commodities, non-fuel, metals, European gas, softwood logs): a price driver for imports at current prices |
| `WORLD_IMF_BRENT_M` | IMF `PCPS` 9.0.0 | Brent crude oil, US dollars per barrel |

The StatFin listing endpoint answers HTTP 429 after roughly ten quick requests; the
probe needed about four seconds between calls. Table metadata takes the short path
(`teul/14mi.px`); the long `statfin_teul_pxt_14mi.px` form returns HTTP 400.

## Source quirks (seen in the live probes)

- **BIS**: `stats.bis.org/api/v1/data/<flow>/<key>/all?format=csv` returns SDMX-CSV
  (v2 `api/v2/data/dataflow/BIS/WS_EER/1.0/<key>` returns the same bytes); `+` joins codes.
  `www.bis.org/statistics/eer/weights*.xlsx` redirects to `www.bis.org/pages/statistics/`.
- **Eurostat**: large requests answer HTTP 413 with "ASYNCHRONOUS_RESPONSE" instead of
  data; split by a dimension. `sinceTimePeriod` limits the years.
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
- **Vero (Tax Administration)**: same PxWeb software as StatFin at
  `vero2.stat.fi/PXWeb/api/v1/fi/Vero/`; codes are Finnish. Unlike StatFin, a
  whole-table POST with an empty query was answered in full (`alv_101`). A variable code
  can contain spaces and parentheses (`Verovuosi (ajanjakso, jolta veron peruste on
  syntynyt)`).
- **CEPII**: files only, under `www.cepii.fr/DATA_DOWNLOAD/`; HEAD requests give the size
  and `Last-Modified`. Some linked files answer HTTP 404 (EQCHANGE weighting matrices).
- **Supply-chain and freight indicators** (registered 2026-12-16; GSCPI and CIF/FOB first
  vintages promoted on PR #40; the BDI pin is its delivery file's checksum):
  - `FI_STATFIN_CIFFOB_Q`, StatFin `tpulk/12gs.px` ("Differences in statistical terms for
    trade in goods between customs and balance of payments", quarterly from 2013Q1).
    Item `G121` is the CIF-FOB conversion, `G11` goods in customs terms; content codes
    `tpulk_C` exports, `tpulk_D` imports, EUR million. Found by a PxWeb search
    (`StatFin?query=CIF`); no other StatFin table matched CIF or FOB except the annual
    supply-use tables (`pt/14y*`, 2021-2023).
  - `NYFED_GSCPI_M`, New York Fed GSCPI, monthly from 1998-01. The file named
    `gscpi_data.xlsx` is a legacy OLE2 `.xls` workbook (needs `xlrd`); sheet "GSCPI
    Monthly Data", columns Date (text, e.g. `31-Jan-1998`) and GSCPI. The whole index
    is re-estimated each release, so history revises.
  - `BDI_MACROBOND_D`: Baltic Dry Index, daily closes from 1985-01-04, Tatu's Macrobond
    export. Licensed: source `restricted` (file in the private research-sources repo, see
    docs/data-layer.md).
