# C2 candidates: training data as stated by each model card

Read from huggingface.co by GitHub Actions (c2 probe job, run 49228779219) at the revisions
pinned in forecasts/competition/c2/lock.toml. None states a training-data cut-off for its
whole training data (forecasts/competition/c2/cutoffs.toml).

Source: https://huggingface.co/amazon/chronos-2/blob/29ec3766d36d6f73f0696f85560a422f50e8498c/README.md
Retrieved: 2026-12-14
> - Subset of [Chronos Datasets](https://huggingface.co/datasets/autogluon/chronos_datasets) (excluding test portion of datasets that overlap with GIFT-Eval)
> - Subset of [GIFT-Eval Pretrain](https://huggingface.co/datasets/Salesforce/GiftEvalPretrain)
> - Synthetic univariate and multivariate data

Source: https://huggingface.co/google/timesfm-2.5-200m-pytorch/blob/1d952420fba87f3c6dee4f240de0f1a0fbc790e3/README.md
Retrieved: 2026-12-14
> - [GiftEvalPretrain](https://huggingface.co/datasets/Salesforce/GiftEvalPretrain)
> - [Wikimedia Pageviews](https://meta.wikimedia.org/wiki/Pageviews_Analysis), cutoff Nov 2023 (see [paper](https://arxiv.org/abs/2310.10688) for details).
> - [Google Trends](https://trends.google.com/trends/) top queries, cutoff EoY 2022 (see [paper](https://arxiv.org/abs/2310.10688) for details).
> - Synthetic and augmented data.

Source: https://huggingface.co/Salesforce/moirai-2.0-R-small/blob/30f43ff08c8494f4943ae1521e9d4e94a0fbb389/README.md
Retrieved: 2026-12-14
> Moirai 2.0 is a decoder-only universal time series forecasting transformer model pre-trained on:
> - Subset of [GIFT-Eval Pretrain](https://huggingface.co/datasets/Salesforce/GiftEvalPretrain), and [Train](https://huggingface.co/datasets/Salesforce/GiftEval) datasets (Non-leaking historical context).

Source: https://huggingface.co/Datadog/Toto-Open-Base-1.0/blob/0411ceb27bdf7fc3e4892e99edc8ad08192dc3c5/README.md
Retrieved: 2026-12-14
> datasets:
> - Salesforce/GiftEvalPretrain
> - autogluon/chronos_datasets

Source: https://huggingface.co/mistralai/Timestral-209M/blob/9874d252ab0aae16f7f7c999f98f98d6ad7d8365/README.md
Retrieved: 2026-12-14
> - Tech report: coming soon!
