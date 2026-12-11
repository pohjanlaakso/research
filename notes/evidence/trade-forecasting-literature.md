# Trade forecasting literature (review of 2026-12-10)

Downloaded by the fetch-papers workflow of the private research-sources repository
(papers/manifest.json there has the sha256 of each file); quotes are taken from those
copies and cite the original URL.

Source: https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2836~6b34f0492c.en.pdf
Retrieved: 2026-12-10
> This three-step approach also outperforms workhorse benchmarks, such as a PCA-OLS model, an elastic net, or a dynamic factor model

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

> this flexible parameterization allows for this scaling factor to take three (possibly) different values in the first three periods after the outbreak of the disease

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

> model extreme observations as random shifts in the stochastic volatility

> combine tran ... sitory and persistent changes in volatility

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

Source: https://www.ecb.europa.eu/pub/pdf/scpwps/ecbwp1059.pdf
Retrieved: 2026-12-10
> Forecasting the world economy is a di

> all methods perform better than a simple benchmark for short horizons (up to three months ahead)

> factor models appear to perform the best

Source: https://www.ecb.europa.eu/pub/pdf/scpwps/ecbwp882.pdf
Retrieved: 2026-12-10
> where world trade results from an aggregation of country

> This paper shows empirically the superiority of direct forecasting methods, in which world trade is directly forecasted

> Factor models in particular prove rather accurate

Source: https://www.federalreserve.gov/econresdata/feds/2015/files/2015013pap.pdf
Retrieved: 2026-12-10
> We propose a model for analyzing euro area trade

> factor models, nowcast

> macroeconomic variables are necessary to generate accurate short-term trade forecasts

Source: https://arxiv.org/pdf/2106.08901
Retrieved: 2026-12-10
> LSTMs are found to produce superior results to DFMs in the nowcasting of three ... global merchandise export values and volumes, and global services exports

Source: https://arxiv.org/pdf/2203.11872
Retrieved: 2026-12-10
> the LSTM’s performance during the COVID-19 pandemic is compared and contrasted with that of the dynamic factor model (DFM)

> were nowcast with actual data vintages

> the LSTM obtained better performance in two-thirds of variable/quarter combinations

Source: https://arxiv.org/pdf/2205.03318
Retrieved: 2026-12-10
> nowcasting US quarterly GDP growth

> The two best performing methodologies in the analysis were long ... memory artificial neural networks (LSTM) and Bayesian vector autoregression (BVAR)

Source: https://www.ecb.europa.eu/pub/pdf/scpwps/ecbwp949.pdf
Retrieved: 2026-12-10
> bridging via factors produces more accurate estimates than traditional bridge equations

> compute early estimates of current quarter GDP (now-casting) in the euro area

Source: https://fraser.stlouisfed.org/files/docs/historical/frbatl/wp/frbatl_wp_2014-07.pdf
Retrieved: 2026-12-10
> This paper documents GDPNow

> with the factor mode ... approach used by Giannone, Reichlin, and Small

> a “nowcasting” model for gross domestic product (GDP) growth that synthesizes the “bridge equation”

> model forecasts are found to be more accurate than a number of statistical benchmarks since 2000

Source: https://www.ecb.europa.eu/press/conferences/shared/pdf/20210615_11th_cft/Petrella_paperT7.pdf
Retrieved: 2026-12-10
> We develop a Bayesian dynamic factor model

> movements in long-run growth, time-varying uncertainty, and fat tails

> The model beats benchmark econometric models and survey expectations at predicting GDP growth over two decades

Source: https://www.federalreserve.gov/econres/feds/bells-and-whistles-of-nowcasting-models-which-matter-and-when.htm
Retrieved: 2026-12-10
> which features of a Bayesian dynamic factor model improve U.S. GDP nowcasts

> Stochastic volatility improves density and tail forecasts in some periods but not point forecasts consistently

Source: https://www.ecb.europa.eu/pub/pdf/scpwps/ecbwp966.pdf
Retrieved: 2026-12-10
> vector autoregression with bayesian shrinkage is an appropriate tool for la

> we are able to handle large unrestricted VARs

> large VARs with shrinkage produce credible impulse responses

Source: https://www.chicagofed.org/~/media/publications/working-papers/2016/wp2016-05-pdf.pdf
Retrieved: 2026-12-10
> strongly influence its performance

> a medium-large MF-BVAR provides an attractive alternative to surveys at the medium term forecast horizons

> modeling in levels versus growth rates strongly

Source: https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2335~4b1503404b.en.pdf
Retrieved: 2026-12-10
> reduced-form VARs benefit from the imposition of an economic prior from the structural model

Source: https://www.federalreserve.gov/pubs/ifdp/2011/1030/ifdp1030.pdf
Retrieved: 2026-12-10
> The methodology is applied to forecasting exports during the recent cycle

> the cyclical elasticity is on average more than twice as large as the trend elasticity

> it appears to improve on simpler models for about half of the countries

Source: https://www.wto.org/english/res_e/reser_e/ersd201709_e.pdf
Retrieved: 2026-12-10
> The integration of IAD allows us to predict 76% to 86% of the changes in global imports

> using an import intensity-adjusted measure of aggregate demand (IAD)

> a better performance than if using GDP

Source: https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp3119~e5562a32b9.en.pdf
Retrieved: 2026-12-10
> European Central Bank’s Multi Country model (ECB-MC)

> Semi-structural model, forecasting

> provides the main reference for the ECB’s staff macroeconomic projections

> foreign demand is computed as a weighted average of import volumes of the trading partners

Source: https://fraser.stlouisfed.org/files/docs/historical/frbdal/workingpapers/frbdal_gwp_275.pdf
Retrieved: 2026-12-10
> structural changes in the trade-to-GDP re ... in 2000 and 2009

Source: https://arxiv.org/pdf/2605.09740
Retrieved: 2026-12-10
> linear candidate at each step against out-of-bag data

> evaluates a tree and a linear candidate at each step

> While gradient boosting with trees is naturally geared toward nonlinearities

> This paper proposes LGB+, a boosting procedure operating on a more inclusive set of basis functions

> it is inefficient in small samples when much of the predictive content is linear

Source: https://arxiv.org/pdf/2008.12477
Retrieved: 2026-12-10
> nonlinearity is the true game changer for macroe- conomic prediction

> the standard factor model remains the best regularization

Source: https://arxiv.org/pdf/2510.11008
Retrieved: 2026-12-10
> We forecast the full conditional distribution of macroeconomic outcomes

> regularization via shrinkage is essential to control model complexity, while introducing nonlinearities yields limited improvements in predictive accuracy

Source: https://arxiv.org/pdf/2103.01201
Retrieved: 2026-12-10
> some do not allow to extrapolate (like regular trees and forests) and some do (when complemented with linear dynamic components)

Source: https://arxiv.org/pdf/2607.22453
Retrieved: 2026-12-10
> Random Forest and XGBoost become notably superior at six and twelve months

> for monthly Canadian inflation

> ARIMA significantly outperforms all machine learning and deep learning models at the one-month horizon

> LSTM and GRU perform well only at the shortest horizon, likely due to overfitting given the limited data

Source: https://arxiv.org/pdf/2509.14805
Retrieved: 2026-12-10
> We study this challenge using Thailand

> Forecasting inflation in small open economies is difficult

> factor models dominate at short horizons

> shrinkage-based regres- sions perform best at longer horizons

> Bayesian Additive Regression Trees underperform across the board in this setting

Source: https://arxiv.org/pdf/2407.00890
Retrieved: 2026-12-10
> we propose a hybrid approach combining

> yielding the most robust and accurate forecasts

> using the FRED-MD database

> only three of the six TSFMs we consider are competitive against a simple AR benchmark

> forecast errors from econometric models and TSFMs are nearly orthogonal at short horizons

Source: https://www.frbsf.org/wp-content/uploads/wp2026-04.pdf
Retrieved: 2026-12-10
> forecasts of U.S. inflation from ChatGPT

> out-of- sample predictions are largely inaccurate and stale, even though forecasts generated in pseudo out-of-sample environments are comparable to exist- ing benchmarks

Source: https://arxiv.org/pdf/2601.06371
Retrieved: 2026-12-10
> A long-standing belief holds that simple time-series methods outper

> USDA ERS monthly commodity price data

> this belief no longer holds with modern time-series foundation models

Source: https://www.dallasfed.org/~/media/documents/research/international/wpapers/2018/0338.pdf
Retrieved: 2026-12-10
> a simple arithmetic average of the current and three previous

> set of in ... flation models

> among 14 emerging market economies (EMEs)

> (the RW-AO model) consistently outperforms its standard competitors

Source: https://www.clevelandfed.org/-/media/project/clevelandfedtenant/clevelandfedsite/publications/working-papers/2024/wp2420.pdf
Retrieved: 2026-12-10
> long-run annual cross-country data for 10 macroeconomic variables

> reasonably well calibrated for forecast horizons of 10 and 25 years

> an AR(1) model and a frequency domain model that does not require the user to take a stand on the order of integration appear reasonably well calibrated

Source: https://arxiv.org/pdf/2308.05263
Retrieved: 2026-12-10
> often do not out-perform more naive, e.g. equally-weighted, approaches

> tests that aim to discriminate between the predictive accuracy of competing combination strategies can have low power, and can lack size control, leading to an outcome that favours the naive approach

Source: https://www.norges-bank.no/globalassets/upload/english/publications/working-papers/2008/norges_bank_working_paper_2008_01.pdf
Retrieved: 2026-12-10
> we generalize their approach to consider forecast density combinations

> we show that neither approach produces accurate real-time forecast densities for recent US data

> If greater weight is given to models that allow for the shifts in volatilities associated with the Great Moderation, predictive density accuracy improves substantially

Source: https://arxiv.org/pdf/2109.13801
Retrieved: 2026-12-10
> egalitarian committees are formed by the ridge regression with shrinkage toward equal weights

> Using data collected from the ECB Survey of Professional Forecasters

> we ﬁnd the superiority of HECA relative to the equal-weight scheme during the COVID-19 recession

Source: https://arxiv.org/pdf/2409.18760
Retrieved: 2026-12-10
> economic agent-based models

> We calibrate our model for all 38 OECD member countries

> It outperforms both the Poledna and AR(1) time series models by a highly statistically significant margin

## Recovered through the Internet Archive and EconStor (2026-12-11)

The original sites refused the download workflow; these are archived (web.archive.org)
or mirrored (econstor.eu) copies, cited by the copy's own address, which the
workflow downloaded on the date given.

Source: https://web.archive.org/web/20260513153948id_/https://www.imf.org/-/media/files/publications/wp/2026/english/wpiea2026048-source-pdf.pdf
Retrieved: 2026-12-11
> multi-region dynamic factor model to nowcast global trade growth

> synchronized global events, such as the 2008 financial crisis

> periods characterized by regional heterogeneity, such as around Covid

> where our multi-factor framework provides superior near-term forecasts

> when a single-factor model performs well

Source: https://web.archive.org/web/20220707011403id_/https://www.imf.org/external/pubs/ft/wp/2011/wp1198.pdf
Retrieved: 2026-12-11
> forecasts of real GDP growth using five alternative models for ten Latin American countries

> the dynamic factor model consistently produces more accurate nowcasts and forecasts relative to other model specifications

Source: https://www.econstor.eu/bitstream/10419/212823/1/bofit-dp2015-013.pdf
Retrieved: 2026-12-11
> the mixed frequency VAR substantially improves predictive accuracy upon a standard VAR

Source: https://web.archive.org/web/20260216061921id_/https://www.nber.org/system/files/working_papers/w28014/w28014.pdf
Retrieved: 2026-12-11
> a recently proposed indicator that covers multiple dimensions of the global economy consistently produces substantial improvements in forecast accuracy

> monthly indicators of global economic activity

> Global developments captured by this indicator turned out to be helpful also for forecasting output growth for country groups and a heterogeneous set of individual countries

Source: https://web.archive.org/web/20260510223240id_/https://www.imf.org/-/media/files/publications/wp/2021/english/wpiea2021293-print-pdf.pdf
Retrieved: 2026-12-11
> adding SWIFT data on documentary collections to the short-term forecast of international trade

> the Covid-19 crisis brought significant non-linearities in the relationship between international trade and its regressors

> showing the usefulness of running MLA forecasts to improve on linear regression forecasts, particularly during large shocks to the world economy

Source: https://web.archive.org/web/20241119134556id_/https://www.elibrary.imf.org/view/journals/001/2022/052/article-A001-en.xml
Retrieved: 2026-12-11
> nowcast GDP growth across a heterogenous group of European economies

> Our DFMs tend to perform better during normal times while many of the ML methods we used performed strongly at identifying turning points

Source: https://web.archive.org/web/20260607053020id_/https://www.imf.org/-/media/files/publications/wp/2025/english/wpiea2025093-print-pdf.pdf
Retrieved: 2026-12-11
> We introduce a nowcasting model of global maritime trade, leveraging satellite-based big data on vessel movements

> The results suggest that our methodology achieves a reasonably good fit with official data

Source: https://web.archive.org/web/20251009061455id_/https://www.imf.org/external/pubs/ft/wp/2011/wp1153.pdf
Retrieved: 2026-12-11
> develops a new forecasting framework for GDP growth in Korea

> the time-series models forecast the aggregate GDP better than the indicator models

> simply summing them up does not seem to produce good forecasts for the aggregate GDP

Source: https://web.archive.org/web/20260310184936id_/https://www.nber.org/system/files/working_papers/w17712/w17712.pdf
Retrieved: 2026-12-11
> This paper introduces a new methodology for the estimation of demand trade elasticities based on an import intensity-adjusted measure of aggregate demand

> We argue that the composition of demand plays a key role in trade dynamics

> improve the goodness of ﬁt of the model signiﬁcantly

Source: https://web.archive.org/web/20260128222609id_/https://www.imf.org/-/media/files/publications/wp/2017/wp17242.pdf
Retrieved: 2026-12-11
> over 80 percent of the decline in trade growth since 2012 relative to 2003–07 can be predicted by weaker economic activity

> can be predicted by weaker economic activity, most notably subdued investment growth

Source: https://web.archive.org/web/20261202165654id_/https://www.nber.org/system/files/working_papers/w16006/w16006.pdf
Retrieved: 2026-12-11
> One of the most striking aspects of the recent recession is the collapse in international trade

> uses disaggregated data on U.S. imports and exports

> shortfall in imports, relative to what would be predicted by a simple import demand relationship

> relative to what would be predicted by a simple import demand relationship

Source: https://web.archive.org/web/20240303230303id_/https://publications.bof.fi/bitstream/handle/10024/47136/BoFER_5_2022.pdf
Retrieved: 2026-12-11
> Growth of Finnish exports has lagged behind the growth of exports in the world market

> This seems to result from both the choice of exports markets and the selection of exported commodities

Source: https://web.archive.org/web/20240808003028id_/https://www.kansascityfed.org/documents/5319/pdf-rwp09-08.pdf
Retrieved: 2026-12-11
> adding stochastic volatility to BVARs materially improves the real-time accuracy of density forecasts

Source: https://web.archive.org/web/20250908011350id_/https://www.nber.org/system/files/working_papers/w22615/w22615.pdf
Retrieved: 2026-12-11
> whether incorporating stochastic volatility improves DSGE forecasts

> We traced the superiority of stochastic-volatility forecasts to superior coverage rates

Source: https://web.archive.org/web/20261004193632id_/https://www.nber.org/system/files/working_papers/w29060/w29060.pdf
Retrieved: 2026-12-11
> Adding covid indicators to a VAR as exogenous controls also makes it possible to recover impulse responses to economic shocks similar to the ones estimated pre-covid

Source: https://web.archive.org/web/20250407002010id_/https://www.nber.org/system/files/working_papers/w24967/w24967.pdf
Retrieved: 2026-12-11
> we propose a LASSO-based procedure that sets some combining weights to zero and shrinks the survivors toward equality

> The vast majority of forecasters should be discarded, and the remainder should be averaged

> The shrinkage direction should be toward a simple average

Source: https://web.archive.org/web/20240626074656id_/https://www.kansascityfed.org/documents/7708/rwp13-05.pdf
Retrieved: 2026-12-11
> the problem of predicting business cycle turning points

> Models produced by BMA and boosting outperform equally-weighted forecasts, even out of sample

Source: https://web.archive.org/web/20251015014350id_/https://www.imf.org/-/media/Files/Publications/WP/2020/English/wpiea2020045-print-pdf.ashx
Retrieved: 2026-12-11
> Applying the framework to Turkey reduces forecast errors

> predict real output growth with lower forecast errors than traditional models

> By combining multiple machine learning models into ensembles, we lower forecast errors even further

Source: https://web.archive.org/web/20260131013457id_/https://www.imf.org/-/media/files/publications/wp/2026/english/wpiea2026020-source-pdf.pdf
Retrieved: 2026-12-11
> incorporating satellite-based nightlight data into a random forest model significantly improves

> economies with significant data gaps

> significantly improves the accuracy of quarterly GDP growth estimates compared with models relying solely on traditional indicators

Source: https://web.archive.org/web/20260320211937id_/https://www.imf.org/-/media/files/publications/wp/2026/english/wpiea2026049-source-pdf.pdf
Retrieved: 2026-12-11
> examines the application of the Bayesian Structural Time Series (BSTS) model to the case of nowcasting quarterly economic growth in Tanzania

> countries with limited access to high-frequency growth data

> outperforming the benchmark model
