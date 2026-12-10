# Trade forecasting literature (review of 2026-12-10)

Downloaded by the fetch-papers workflow of the private research-sources repository
(papers/manifest.json there has the sha256 of each file); quotes are taken from those
copies and cite the original URL.

Source: https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2836~6b34f0492c.en.pdf
Retrieved: 2026-12-10
> the latter are found to outperform not only the tree-based techniques, but also more “traditional” linear and non-linear techniques (OLS, Markov-switching, quantile regression)

> We find that both pre-selection and factor extraction significantly improve the accuracy of machine-learning-based predictions.

> This three-step approach also outperforms workhorse benchmarks, such as a PCA-OLS model, an elastic net, or a dynamic factor model.

> triplet is formed by the Least Angle Regression (Efron et al., 2004) for pre-selection, principal component analysis (PCA) for factor extraction, and the Macroeconomic Random Forest (MRF; Goulet-Coulombe, 2020) for prediction

> most of the literature on nowcasting trade relied on dynamic factor models

> such techniques might be ill-equipped to deal with the small samples of macroeconomic time series

> We find however that an equally weighted pool of predictions à la Amisano and Geweke (2017) does not improve forecast accuracy.

> the purpose is not only to predict trade for the current month

> We nowcast world trade using machine learning, distinguishing between tree-based methods (random forest, gradient boosting) and their regression-based counterparts (macroeconomic random forest, linear gradient boosting).

> machine learning based on trees, which are the most common in the literature, have generally limited performances compared to a simpler OLS

Source: https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp3004~3ce9d0d8ca.en.pdf
Retrieved: 2026-12-10
> We provide a versatile nowcasting toolbox that supports three model classes (dynamic factor models, large Bayesian VAR, bridge equations) and offers methods to manage data selection and adjust for Covid-19 observations.

> performing model class depend on the context: dynamic factor models outperform bridge equations in some contexts

> OLS equations tend to have poor predictive performances in a high-dimensional set-up

> uses a combination of simple bridge equations based on one or two monthly predictors and one (or none) quarterly predictors

> The idea of B-BVAR is to align all frequencies to the lowest one by treating the higher frequency variables (monthly in our case) as multiple observations at lower frequency (quarterly in our case).

> Bayesian shrinkage can make Bayesian VAR (BVAR) models suitable for high-dimensional problems

> Besides GDP, DFMs have also been used to nowcast world trade

> Covid corrections can improve out-of-sample performances over the post-Covid period

> The other model parameters (in A𝑖 with 𝑖 > 0) are estimated by combining a Minnesota prior (Litterman, 1979) and the sum-of-coefficients prior (Doan et al., 1984).

> In the toolbox, this is done using an auxiliary BVAR with 6 lags

> The toolbox ... the three most prominent model classes for nowcasting

Source: https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2461~fe732949ee.en.pdf
Retrieved: 2026-12-10
> the ad-hoc strategy of dropping these observations may be acceptable for the purpose of parameter ... However, disregarding these recent data is inappropriate for forecasting the future evolution of the economy, because it vastly underestimates uncertainty.

> explicitly modeling the change in shock ... around the time of the pandemic

> this flexible parameterization allows for this scaling factor to take three (possibly) different values in the first three periods after the outbreak of the disease, and to decay at a rate 1-ρ after that

> when estimating a Vector Autoregression

> implicitly weighting observations inversely proportional to their innovation variance

> the residual variance after May will decay

Source: https://www.ecb.europa.eu/pub/pdf/scpwps/ecbwp833.pdf
Retrieved: 2026-12-10
> The standard formulation for the export equation is commonly based on the partial-equilibrium imperfect-substitutes model of international trade presented in Goldstein and Khan (1985)

> the analysis is conducted within a single equation error correction framework

> we find little evidence that there is one indicator consistently outperforming the other in terms of explaining and ... euro area exports

> models that have some simple autoregressive rules for foreign demand and the real exchange rate (approaches B and D), a corresponding steep increase in the RMSE is recorded, which reflects the errors introduced by forecasting the explanatory variables as well.

> this chart shows that the models assuming perfect foresight for the explanatory variables are characterised by a rather modest increase in fore

> uncertainty as the horizon increases from 1 to 8 quarters (approaches A and C). By contrast models that have some simple autoregressive rules for foreign demand and the real exchange rate

> indicator that best explains and helps forecast export developments

> alternative cost and price competitiveness measures

Source: https://www.norges-bank.no/contentassets/5f6ee92052ad49918658826720a8bed9/norges_bank_working_paper_2013_06.pdf
Retrieved: 2026-12-10
> MIxed DAta Sampling (MIDAS) models, mixed frequency ... and mixed frequency factor models

> Empirical studies show that mixed-frequency data matter

> One of the early approaches to deal with mixed-sampling frequency is bridge equations, still very common in central banks

> Bridge equations are a useful instrument especially in nowcasting, since the more information becomes available, the more accurate they are in terms of RMSE.

> In this paper we provide an overview of the most common techniques

> we consider the state-space approaches, presenting mixed-frequency

> Both are system approaches that jointly describe the dynamics of the variable to be explained and of the indicators

Source: https://www.bundesbank.de/resource/blob/703856/08713df26804d95c5fc4e0a94d18bada/472B63F073F071307366337C94F8C870/2014-10-21-dkp-26-data.pdf
Retrieved: 2026-12-10
> MIDAS is a direct multi-step nowcasting tool, whereas bridge equations are based on iterated forecasts

Source: https://www.clevelandfed.org/-/media/project/clevelandfedtenant/clevelandfedsite/publications/working-papers/2021/wp2102r.pdf
Retrieved: 2026-12-10
> outlier-augmented SV that combine ... persistent changes in volatility

> The resulting density forecasts for the COVID-19 period are much less sensitive to outliers in the data than standard

> a conventional SV model expects all changes in volatility to be persistent

> Keywords: Bayesian VARs, stochastic volatility, outliers

Source: https://arxiv.org/pdf/2006.12724
Retrieved: 2026-12-10
> I develop Macroeconomic Random Forest (MRF), an algorithm adapting the canonical Machine Learning (ML) tool to flexibly model evolving parameters in a linear macro equation.

> Unlike most ML-based methods, MRF is directly interpretable

Source: https://arxiv.org/pdf/2205.04216
Retrieved: 2026-12-10
> thereby mitigating the risk of identifying a single “best” forecast

> Blanc and Setzer (2020) explained why, in practice, equal weights are often a good choice

> This paper provides an up-to-date review of the extensive literature on forecast combinations

Source: https://arxiv.org/pdf/2506.15705
Retrieved: 2026-12-10
> Each model operated in a purely univariate setting

> The Moirai variants outperformed Persistence and ARIMA across several horizons and matched industry benchmarks.

> the findings revealed small and systematic post-shock biases that suggest a need for multivariate extensions that incorporate other indicators

> systematic zero-shot evaluations of TSFMs for macroeconomic indicators forecasting

> Without any fine-tuning

> tasked with predicting the quarterly year-on-year growth rates of four headline series: National GDP

Source: https://www.wto.org/english/res_e/reser_e/ersd200605_e.pdf
Retrieved: 2026-12-10
> This paper develops a set of time series models to provide short-term forecasts (6 to 18 months ahead) of international trade

> a focus on import growth as the core variable

> time series forecasts have a lot to offer compared to ... information- and resource intensive approaches
