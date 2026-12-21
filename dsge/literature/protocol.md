# Literature review for the trade DSGE: protocol and synthesis

Status: run 2026-12-21, before the model specification was frozen (decision D11 of the
proposal, approved by Tatu 2026-12-21).

## Question

Which small open economy model designs (DSGE and semi-structural) best represent trade
volumes and prices, imported intermediates, pass-through and foreign shocks for a
euro-area member, and how are such models used next to a BVAR (long-run checks,
conditional forecasts, scenarios)?

## Search

- Engine: OpenAlex works API (`api.openalex.org/works?search=`), relevance order, top 25
  results per query, run once. Script: `dsge/literature/search.py`; raw results with
  verbatim abstracts: `candidates.json`.
- Deviation from docs/literature/protocol.md: that protocol restricts searching to the
  sites approved in research-sources. OpenAlex indexes those publishers and many
  journals, and it returns abstracts in a machine-readable form, so it was used instead
  of per-site web search. Quotes are OpenAlex's abstract text; the DOI or OpenAlex id is
  the source link.
- Queries D01-D12 are listed in `search.py` (estimated SOE DSGE; imported intermediates;
  pass-through; PCP/LCP pricing; monetary union; foreign shock transmission; two-sector;
  trade elasticities and import-intensity-adjusted demand; DSGE vs BVAR forecasting;
  conditional forecasts and scenarios; semi-structural models; Finland).

## Screening

Stage 1 on title, stage 2 on abstract. Log: `screening.csv` (one row per candidate).

Include: an open-economy DSGE or semi-structural model, or empirical evidence on a trade
block element (trade elasticities, import intensity, pass-through, pricing currency,
foreign shock transmission), or a method for using DSGE models next to VARs (forecast
comparison, DSGE-VAR, conditioning, scenarios).

Exclude: E1 off topic (not open-economy macro modelling or trade equations, or a focus
outside the trade block such as housing, banking, macroprudential or digital currency);
E3 duplicate of another record (working paper and journal versions); E4 no abstract
available to quote; E5 features specific to emerging economies (foreign-exchange
constraints, remittances, dollarisation) that do not carry over to Finland.

## Synthesis: what the included papers imply for the design

Numbers in brackets are `idx` in screening.csv.

1. A small model can carry the open-economy dimension. A small micro-founded model of
   Australia attributes a substantial share of output and inflation volatility to foreign
   shocks, close to VAR evidence [109]. Compact euro-member models exist with the same
   structure as ours: MEDSEA for Malta has a tradable and a non-tradable sector, an
   exogenous interest rate and exchange rate because of EMU membership, and is calibrated
   to key data ratios [12].
2. Foreign shocks are the main risk. Structural SOE models can understate foreign shocks
   [107, 105]; correlated foreign shocks only partly help [107]. Design response: the
   foreign block is an estimated VAR with a full covariance matrix, and a diagnostic
   compares the share of trade variance from foreign shocks with the BVAR's.
3. Import demand: import-intensity-adjusted demand explains trade dynamics better than
   GDP [156], with investment and exports the most import-intensive components [156, 159];
   it can miss episodes driven by financing conditions [170]. Design response: imports
   split into intermediate imports (sector output) and final-demand imports weighted by
   input-output import shares, with the real interest rate entering demand.
4. Pass-through is incomplete and time-varying [53, 55, 60, 61, 41], and pricing currency
   matters (PCP, LCP, dominant-currency pricing nest in one model [65, 69, 80]). Design
   response: export prices are a mix of producer-currency and local-currency pricing with
   an estimated share; import prices adjust gradually to foreign prices in euro.
5. Two sectors: excess demand works differently in tradable and non-tradable sectors, the
   trade balance absorbing much of it in the tradable sector [141]; price rigidity differs
   across sectors [147].
6. Forecasting: open-economy DSGE models can compare well with VARs [0], but no single
   method dominates and relative accuracy changes over time [181]; BVARs are better
   calibrated for event probabilities [193]. Design response: the DSGE model is not a
   forecast competitor; it is a structural check and scenario tool next to the BVAR.
7. Conditioning: forecasts conditioned on outside judgement can be computed as the most
   likely conditional forecasts from the DSGE model, and the structural shocks needed to
   reproduce them give an implausibility index; the RBNZ applied this to BVAR inflation
   forecasts [216]. Design response: this is the long-run cross-check (implied shocks)
   and the scenario method.
8. Semi-structural alternatives (QPM family and successors) are widely used for
   forecasting and policy analysis [225, 229, 230, 240]; the hybrid design takes their
   simple domestic-demand equations but keeps a micro-founded trade and pricing core.
9. The Bank of Finland's own DSGE model (Aino 2) is large-scale with an explicit banking
   sector [244, 253]; this project's model is deliberately small and trade-focused.

Counts (from screening.csv): candidates, stage-1 and stage-2 decisions are reported in
the note produced from this review.
