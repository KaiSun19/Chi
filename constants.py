from classes import FredIndicator

IS_TESTING = True

COUNTRY_CURRENCY = {
    "US": "USD",
    "CA": "CAD",
    "GB": "GBP",
}

FRED_INDICATORS: dict[str, FredIndicator] = {

    # Inflation (3)
    "CPIAUCSL": {
        "name": "headline_cpi",
        "category": "inflation",
        "frequency": "monthly",
        "description": "Consumer Price Index for All Urban Consumers. Measures changes in the prices paid by consumers for a broad basket of goods and services. Primary measure of headline US inflation.",
        "importance": "critical",
    },
    "CPILFESL": {
        "name": "core_cpi",
        "category": "inflation",
        "frequency": "monthly",
        "description": "Consumer Price Index excluding food and energy. Measures underlying consumer inflation while filtering out more volatile price components.",
        "importance": "high",
    },
    "PCEPILFE": {
        "name": "core_pce",
        "category": "inflation",
        "frequency": "monthly",
        "description": "Personal Consumption Expenditures Price Index excluding food and energy. The Federal Reserve's preferred underlying inflation measure.",
        "importance": "critical",
    },

    # Economic growth (3)
    "GDPC1": {
        "name": "real_gdp",
        "category": "economic_growth",
        "frequency": "quarterly",
        "description": "Real Gross Domestic Product, adjusted for inflation. Measures the overall size and growth of the US economy.",
        "importance": "critical",
    },
    "INDPRO": {
        "name": "industrial_production",
        "category": "economic_growth",
        "frequency": "monthly",
        "description": "Measures real output from US manufacturing, mining, and utilities. Provides insight into industrial and manufacturing activity.",
        "importance": "high",
    },
    "RSAFS": {
        "name": "retail_sales",
        "category": "economic_growth",
        "frequency": "monthly",
        "description": "Advance Retail Sales: Retail and Food Services. Measures consumer spending at retail businesses and provides insight into consumer demand.",
        "importance": "high",
    },

    # Employment (3)
    "UNRATE": {
        "name": "unemployment_rate",
        "category": "employment",
        "frequency": "monthly",
        "description": "Civilian Unemployment Rate. Measures the percentage of the labour force that is unemployed and actively seeking work.",
        "importance": "critical",
    },
    "PAYEMS": {
        "name": "nonfarm_payrolls",
        "category": "employment",
        "frequency": "monthly",
        "description": "Total nonfarm payroll employment. Measures the number of employees across US nonfarm businesses and government, providing insight into job creation.",
        "importance": "critical",
    },
    "ICSA": {
        "name": "initial_jobless_claims",
        "category": "employment",
        "frequency": "weekly",
        "description": "Initial Claims for Unemployment Insurance. Measures new applications for unemployment benefits and provides a more timely indication of labour-market deterioration.",
        "importance": "high",
    },

    # Monetary policy (2)
    "DFF": {
        "name": "effective_federal_funds_rate",
        "category": "monetary_policy",
        "frequency": "daily",
        "description": "Effective Federal Funds Rate. Represents the overnight interbank lending rate and reflects the prevailing level of US monetary policy.",
        "importance": "critical",
    },
    "DFEDTARU": {
        "name": "fed_target_upper_bound",
        "category": "monetary_policy",
        "frequency": "daily",
        "description": "Upper limit of the Federal Reserve's federal funds target range. Indicates the Fed's stated policy-rate setting.",
        "importance": "high",
    },

    # Interest rates (3)
    "DGS2": {
        "name": "treasury_2y",
        "category": "interest_rates",
        "frequency": "daily",
        "description": "2-Year US Treasury Constant Maturity Rate. Reflects market expectations for short-to-medium-term interest rates and monetary policy.",
        "importance": "high",
    },
    "DGS10": {
        "name": "treasury_10y",
        "category": "interest_rates",
        "frequency": "daily",
        "description": "10-Year US Treasury Constant Maturity Rate. Represents longer-term borrowing costs and market expectations for economic growth and inflation.",
        "importance": "critical",
    },
    "DFII10": {
        "name": "real_treasury_10y",
        "category": "interest_rates",
        "frequency": "daily",
        "description": "10-Year Treasury Inflation-Indexed Security Rate. Represents the market's implied real interest rate after accounting for inflation expectations.",
        "importance": "high",
    },

    # Equity market (2)
    "SP500": {
        "name": "sp500",
        "category": "equity_market",
        "frequency": "daily",
        "description": "S&P 500 Index. Tracks the performance of 500 leading US companies and provides a broad measure of US large-cap equity-market direction.",
        "importance": "critical",
    },
    "NASDAQ100": {
        "name": "nasdaq_100",
        "category": "equity_market",
        "frequency": "daily",
        "description": "NASDAQ-100 Index. Tracks 100 of the largest non-financial companies listed on Nasdaq and provides insight into large-cap growth and technology-oriented equities.",
        "importance": "high",
    },

    # Volatility and risk (1)
    "VIXCLS": {
        "name": "vix",
        "category": "volatility_risk",
        "frequency": "daily",
        "description": "CBOE Volatility Index. Measures the market's expected 30-day volatility implied by S&P 500 options prices. Serves as the primary indicator of equity-market uncertainty and investor risk sentiment.",
        "importance": "critical",
    },

    # Financial conditions (2)
    "NFCI": {
        "name": "national_financial_conditions",
        "category": "financial_conditions",
        "frequency": "weekly",
        "description": "Chicago Fed National Financial Conditions Index. Summarises financial conditions across money markets, debt and equity markets, and the traditional banking system. Higher values indicate tighter financial conditions.",
        "importance": "high",
    },
    "BAMLH0A0HYM2": {
        "name": "high_yield_credit_spread",
        "category": "financial_conditions",
        "frequency": "daily",
        "description": "ICE BofA US High Yield Index Option-Adjusted Spread. Measures the additional yield investors demand to hold below-investment-grade corporate bonds relative to comparable Treasury securities. Rising spreads can indicate deteriorating credit sentiment.",
        "importance": "high",
    },

    # Commodities and currencies (2)
    "DCOILWTICO": {
        "name": "wti_crude_oil",
        "category": "commodities_currencies",
        "frequency": "daily",
        "description": "West Texas Intermediate crude oil spot price. Provides insight into energy-market conditions, inflationary pressure, and supply-demand dynamics.",
        "importance": "medium",
    },
    "DTWEXBGS": {
        "name": "broad_us_dollar_index",
        "category": "commodities_currencies",
        "frequency": "daily",
        "description": "Nominal Broad US Dollar Index. Measures the US dollar against a broad basket of foreign currencies and provides insight into global currency conditions and financial pressure.",
        "importance": "medium",
    },
}

ALL_FRED_INDICATORS_SERIES_IDS = list(FRED_INDICATORS)

ETFS = [
    {
        "name": "ISHARES CORE GLOBAL AGGREGATE BOND UCITS ETF",
        "category": "Bonds",
        "ticker": "BNDW",
        "uk_proxy": "AGBP.L",
        "description": "Broad U.S. investment-grade bonds.",
    },
    {
        "name": "ISHARES USD TREASURY BOND 1-3YR UCITS ETF",
        "category": "Bonds",
        "ticker": "SHY",
        "uk_proxy": "IBTS.L",
        "description": "Shorter maturities — lower volatility.",
    },
    {
        "name": "iShares iBoxx $ Investment Grade Corporate",
        "category": "Bonds",
        "ticker": "LQD",
        "uk_proxy": None,
        "description": "U.S. corporate bonds.",
    },
    {
        "name": "iShares 20+ Yr Treasury Bond ETF",
        "category": "Bonds",
        "ticker": "TLT",
        "uk_proxy": None,
        "description": "Long-duration U.S. Treasuries.",
    },
    {
        "name": "iShares U.S. Treasury Bond ETF",
        "category": "Bonds",
        "ticker": "GOVT",
        "uk_proxy": None,
        "description": "U.S. government bonds diversified maturities.",
    },
    {
        "name": "iShares TIPS Bond ETF",
        "category": "Bonds",
        "ticker": "TIP",
        "uk_proxy": None,
        "description": "Inflation-protected treasuries.",
    },
    {
        "name": "ISHARES USD HIGH YIELD CORP BOND UCITS ETF",
        "category": "Bonds",
        "ticker": "HYG",
        "uk_proxy": "SHYU.L",
        "description": "High-yield “junk” bonds.",
    },
    {
        "name": "iShares Emerging Markets Bond",
        "category": "Bonds",
        "ticker": "EMB",
        "uk_proxy": None,
        "description": "EM sovereign/corporate bonds.",
    },
    {
        "name": "PIMCO Active Bond ETF",
        "category": "Bonds",
        "ticker": "BOND",
        "uk_proxy": None,
        "description": "Actively managed diversified bond ETF.",
    },
    {
        "name": "Vanguard Total International Bond ETF",
        "category": "Bonds",
        "ticker": "BNDX",
        "uk_proxy": None,
        "description": "Non-U.S. bonds hedged vs USD.",
    },
    {
        "name": "GraniteShares Gold Mini Trust",
        "category": "Commodities",
        "ticker": "BAR",
        "uk_proxy": None,
        "description": "Smaller gold ETP position.",
    },
    {
        "name": "Global X Copper Miners ETF",
        "category": "Commodities",
        "ticker": "COPX",
        "uk_proxy": None,
        "description": "Copper ETF",
    },
    {
        "name": "ISHARES DIVERSIFIED COMMODITY SWAP UCITS ETF",
        "category": "Commodities",
        "ticker": "DBC",
        "uk_proxy": "ICOM",
        "description": "Broad commodities basket.",
    },
    {
        "name": "WisdomTree Core Physical Gold",
        "category": "Commodities",
        "ticker": "GLDM",
        "uk_proxy": "GLDW",
        "description": "Tracks gold price via an ETP.",
    },
    {
        "name": "United States Oil Fund",
        "category": "Commodities",
        "ticker": "USO",
        "uk_proxy": None,
        "description": "Tracks oil futures price.",
    },
    {
        "name": "Teucrium Corn Fund",
        "category": "Commodities",
        "ticker": "CORN",
        "uk_proxy": None,
        "description": "Corn futures exposure.",
    },
    {
        "name": "Invesco S&P GSCI Commodity-Indexed Trust",
        "category": "Commodities",
        "ticker": "GSG",
        "uk_proxy": None,
        "description": "Broad commodity exposure.",
    },
    {
        "name": "United States Natural Gas Fund",
        "category": "Commodities",
        "ticker": "UNG",
        "uk_proxy": None,
        "description": "Natural gas exposure.",
    },
    {
        "name": "iShares MSCI Agriculture Producers ETF",
        "category": "Commodities",
        "ticker": "VEGI",
        "uk_proxy": None,
        "description": "Agriculture futures exposure.",
    },
    {
        "name": "Global X Uranium ETF",
        "category": "Commodities",
        "ticker": "URA",
        "uk_proxy": None,
        "description": "Uranium mining and nuclear components",
    },
    {
        "name": "GLOBAL X LITHIUM & BATTERY TECH UCITS ETF",
        "category": "Commodities",
        "ticker": "LIT",
        "uk_proxy": "LITG",
        "description": "Lithium and manufacture",
    },
    {
        "name": "INVESCO PHYSICAL SILVER ETC",
        "category": "Commodities",
        "ticker": "SLVP",
        "uk_proxy": None,
        "description": "Silver commodity exposure.",
    },
    {
        "name": "iShares MSCI Emerging Markets ETF",
        "category": "Global markets",
        "ticker": "EEM",
        "uk_proxy": None,
        "description": "Emerging markets exposure (e.g., China, India).",
    },
    {
        "name": "iShares MSCI EAFE ETF",
        "category": "Global markets",
        "ticker": "EFA",
        "uk_proxy": None,
        "description": "Europe, Australasia, Far East equity index.",
    },
    {
        "name": "iShares China Large-Cap ETF",
        "category": "Global markets",
        "ticker": "FXI",
        "uk_proxy": None,
        "description": "Direct China equity focus",
    },
    {
        "name": "Vanguard FTSE Europe ETF",
        "category": "Global markets",
        "ticker": "VGK",
        "uk_proxy": None,
        "description": "European markets only",
    },
    {
        "name": "iShares Latin America ETF",
        "category": "Global markets",
        "ticker": "ILF",
        "uk_proxy": None,
        "description": "Latin American equities.",
    },
    {
        "name": "XTRACKERS MSCI WORLD EX USA UCITS ETF",
        "category": "Global markets",
        "ticker": "VEA",
        "uk_proxy": "XMWX",
        "description": "Developed international markets.",
    },
    {
        "name": "Vanguard FTSE All-World ex-U.S. ETF",
        "category": "Global markets",
        "ticker": "VEU",
        "uk_proxy": None,
        "description": "Broad global markets ex-U.S",
    },
    {
        "name": "iShares US Property Yield UCITS",
        "category": "REIT",
        "ticker": "IYR",
        "uk_proxy": "IUSP.L",
        "description": "U.S. REIT exposure.",
    },
    {
        "name": "ISHARES AI INFRASTRUCTURE UCITS ETF",
        "category": "Thematic ETFs",
        "ticker": "DTCR",
        "uk_proxy": "AINF.L",
        "description": "AI Infrastructure companies.",
    },
    {
        "name": "ISHARES S&P 500 INFORMATION TECHNOLOGY SECTOR UCITS ETF",
        "category": "Thematic ETFs",
        "ticker": "XLK",
        "uk_proxy": "IUIT.L",
        "description": "U.S. tech sector leaders.",
    },
    {
        "name": "ISHARES MSCI GLOBAL SEMICONDUCTORS UCITS ETF",
        "category": "Thematic ETFs",
        "ticker": "SEMI",
        "uk_proxy": None,
        "description": "Chip-makers & semiconductors.",
    },
    {
        "name": "First Trust Cloud Computing ETF",
        "category": "Thematic ETFs",
        "ticker": "SKYY",
        "uk_proxy": None,
        "description": "Cloud tech exposure.",
    },
    {
        "name": "iShares Global Clean Energy ETF",
        "category": "Thematic ETFs",
        "ticker": "ICLN",
        "uk_proxy": None,
        "description": "Renewable energy exposure.",
    },
    {
        "name": "Energy Select Sector ETF",
        "category": "Thematic ETFs",
        "ticker": "XLE",
        "uk_proxy": None,
        "description": "Oil & gas energy producers.",
    },
    {
        "name": "INVESCO CONSUMER STAPLES S&P US SELECT SECTOR UCITS ETF",
        "category": "Thematic ETFs",
        "ticker": "XLP",
        "uk_proxy": "XLPS",
        "description": "Defensive consumer goods.",
    },
    {
        "name": "Health Care Select Sector ETF",
        "category": "Thematic ETFs",
        "ticker": "XLV",
        "uk_proxy": None,
        "description": "Broad healthcare exposure.",
    },
    {
        "name": "iShares Russell 2000 ETF",
        "category": "US Equities",
        "ticker": "IWM",
        "uk_proxy": None,
        "description": "Exposure to U.S. small-cap companies",
    },
    {
        "name": "iShares U.S. Growth ETF",
        "category": "US Equities",
        "ticker": "IUSG",
        "uk_proxy": None,
        "description": "U.S. stocks with growth characteristics",
    },
    {
        "name": "iShares U.S. Value ETF",
        "category": "US Equities",
        "ticker": "IUSV",
        "uk_proxy": None,
        "description": "U.S. stocks with value characteristics",
    },
    {
        "name": "ProShares Ultra S&P500",
        "category": "US Equities",
        "ticker": "SSO",
        "uk_proxy": None,
        "description": "Leveraged exposure",
    },
    {
        "name": "INVESCO EQQQ NASDAQ-100 UCITS ETF",
        "category": "US Equities",
        "ticker": "QQQ",
        "uk_proxy": "EQGB",
        "description": "Tracks Nasdaq-100 — tech-heavy",
    },
    {
        "name": "SPDR S&P US DIVIDEND ARISTOCRATS UCITS ETF",
        "category": "US Equities",
        "ticker": "NOBL",
        "uk_proxy": "USDV",
        "description": "Focuses on dividend-paying U.S. stocks.",
    },
    {
        "name": "VANGUARD S&P 500 UCITS ETF",
        "category": "US Equities",
        "ticker": "VOO",
        "uk_proxy": "VUAG",
        "description": "One of the most liquid broad market ETFs.",
    },
]

INCOMPLETE_ETFS = ["SEMI"]


BACKTEST_ETFS = [
    # BONDS
    {
        "name": "Vanguard Total World Bond ETF",
        "category": "Bonds",
        "ticker": "BNDW",
        "uk_proxy": "AGBP",
        "description": "Broad global investment-grade bond exposure.",
    },
    {
        "name": "iShares 1-3 Year Treasury Bond ETF",
        "category": "Bonds",
        "ticker": "SHY",
        "uk_proxy": "IBTS",
        "description": "Short-duration US Treasury bonds.",
    },
    {
        "name": "iShares iBoxx $ Investment Grade Corporate Bond ETF",
        "category": "Bonds",
        "ticker": "LQD",
        "uk_proxy": None,
        "description": "US investment-grade corporate bonds.",
    },
    {
        "name": "iShares 20+ Year Treasury Bond ETF",
        "category": "Bonds",
        "ticker": "TLT",
        "uk_proxy": None,
        "description": "Long-duration US Treasury bonds.",
    },
    {
        "name": "iShares TIPS Bond ETF",
        "category": "Bonds",
        "ticker": "TIP",
        "uk_proxy": None,
        "description": "US inflation-protected Treasury bonds.",
    },
    {
        "name": "iShares iBoxx High Yield Corporate Bond ETF",
        "category": "Bonds",
        "ticker": "HYG",
        "uk_proxy": "SHYU",
        "description": "US high-yield corporate bonds.",
    },
    {
        "name": "iShares J.P. Morgan USD Emerging Markets Bond ETF",
        "category": "Bonds",
        "ticker": "EMB",
        "uk_proxy": None,
        "description": "Emerging-market sovereign and corporate bonds.",
    },
    {
        "name": "Vanguard Total International Bond ETF",
        "category": "Bonds",
        "ticker": "BNDX",
        "uk_proxy": None,
        "description": "International investment-grade bonds hedged to USD.",
    },

    # COMMODITIES
    {
        "name": "Invesco DB Commodity Index Tracking Fund",
        "category": "Commodities",
        "ticker": "DBC",
        "uk_proxy": "ICOM",
        "description": "Diversified exposure to commodity futures.",
    },
    {
        "name": "SPDR Gold MiniShares Trust",
        "category": "Commodities",
        "ticker": "GLDM",
        "uk_proxy": "GLDW",
        "description": "Physical gold exposure.",
    },
    {
        "name": "Global X Copper Miners ETF",
        "category": "Commodities",
        "ticker": "COPX",
        "uk_proxy": None,
        "description": "Companies involved in copper mining.",
    },
    {
        "name": "United States Oil Fund",
        "category": "Commodities",
        "ticker": "USO",
        "uk_proxy": None,
        "description": "Oil futures exposure.",
    },
    {
        "name": "Teucrium Corn Fund",
        "category": "Commodities",
        "ticker": "CORN",
        "uk_proxy": None,
        "description": "Corn futures exposure.",
    },
    {
        "name": "United States Natural Gas Fund",
        "category": "Commodities",
        "ticker": "UNG",
        "uk_proxy": None,
        "description": "Natural gas futures exposure.",
    },
    {
        "name": "Global X Uranium ETF",
        "category": "Commodities",
        "ticker": "URA",
        "uk_proxy": None,
        "description": "Uranium mining and nuclear energy companies.",
    },
    {
        "name": "Global X Lithium & Battery Tech ETF",
        "category": "Commodities",
        "ticker": "LIT",
        "uk_proxy": "LITG",
        "description": "Lithium mining and battery technology companies.",
    },

    # US EQUITIES
    {
        "name": "Vanguard S&P 500 ETF",
        "category": "Stocks",
        "ticker": "VOO",
        "uk_proxy": "VUAG",
        "description": "Large-cap US equity market exposure.",
    },
    {
        "name": "iShares Russell 2000 ETF",
        "category": "Stocks",
        "ticker": "IWM",
        "uk_proxy": None,
        "description": "US small-cap equities.",
    },
    {
        "name": "iShares US Growth ETF",
        "category": "Stocks",
        "ticker": "IUSG",
        "uk_proxy": None,
        "description": "US equities with growth characteristics.",
    },
    {
        "name": "iShares US Value ETF",
        "category": "Stocks",
        "ticker": "IUSV",
        "uk_proxy": None,
        "description": "US equities with value characteristics.",
    },
    {
        "name": "Invesco QQQ Trust",
        "category": "Stocks",
        "ticker": "QQQ",
        "uk_proxy": "EQGB",
        "description": "NASDAQ-100 exposure, heavily weighted towards growth and technology.",
    },
    {
        "name": "ProShares S&P 500 Dividend Aristocrats ETF",
        "category": "Stocks",
        "ticker": "NOBL",
        "uk_proxy": "USDV",
        "description": "Established US companies with consistent dividend growth.",
    },

    # INTERNATIONAL EQUITIES
    {
        "name": "iShares MSCI Emerging Markets ETF",
        "category": "Stocks",
        "ticker": "EEM",
        "uk_proxy": None,
        "description": "Emerging-market equities including China, India and Taiwan.",
    },
    {
        "name": "iShares MSCI EAFE ETF",
        "category": "Stocks",
        "ticker": "EFA",
        "uk_proxy": None,
        "description": "Developed markets outside the US and Canada.",
    },
    {
        "name": "iShares China Large-Cap ETF",
        "category": "Stocks",
        "ticker": "FXI",
        "uk_proxy": None,
        "description": "Large-cap Chinese equities.",
    },
    {
        "name": "Vanguard FTSE Europe ETF",
        "category": "Stocks",
        "ticker": "VGK",
        "uk_proxy": None,
        "description": "European equity market exposure.",
    },

    # THEMATIC EQUITIES
    {
        "name": "iShares US Technology ETF",
        "category": "Stocks",
        "ticker": "XLK",
        "uk_proxy": "IUIT",
        "description": "US technology sector exposure.",
    },
    {
        "name": "iShares Semiconductor ETF",
        "category": "Stocks",
        "ticker": "SOXX",
        "uk_proxy": "SEMI",
        "description": "Semiconductor manufacturers and equipment companies.",
    },
    {
        "name": "First Trust Cloud Computing ETF",
        "category": "Stocks",
        "ticker": "SKYY",
        "uk_proxy": None,
        "description": "Cloud computing and infrastructure companies.",
    },
    {
        "name": "iShares Global Clean Energy ETF",
        "category": "Stocks",
        "ticker": "ICLN",
        "uk_proxy": None,
        "description": "Renewable energy companies.",
    },
    {
        "name": "Energy Select Sector SPDR Fund",
        "category": "Stocks",
        "ticker": "XLE",
        "uk_proxy": None,
        "description": "US energy producers and services.",
    },
    {
        "name": "Consumer Staples Select Sector SPDR Fund",
        "category": "Stocks",
        "ticker": "XLP",
        "uk_proxy": "XLPS",
        "description": "Defensive US consumer staples companies.",
    },
    {
        "name": "Health Care Select Sector SPDR Fund",
        "category": "Stocks",
        "ticker": "XLV",
        "uk_proxy": None,
        "description": "US healthcare sector exposure.",
    },

    # REAL ESTATE
    {
        "name": "iShares US Real Estate ETF",
        "category": "REIT",
        "ticker": "IYR",
        "uk_proxy": "IUSP",
        "description": "US real estate investment trusts.",
    },
]

CONSTRAINT_DESCS = { "asset_weight" : "maximum weight of any single asset, expressed as a percentage; the optimizer independently enforces fixed per-asset weights between 0 and 1", "category_weight": "minimum or maximum total weight allocated to a named asset category, expressed as a fraction from 0 to 1", "cvar": "maximum portfolio daily 95% CVaR loss as a percentage", "cvar_down": "maximum portfolio daily 95% CVaR loss on benchmark-down days as a percentage", "beta": "portfolio beta requirement relative to benchmark" }

ETF_TICKERS = ['BNDW', 'SHY', 'LQD', 'TLT', 'TIP', 'HYG', 'EMB', 'BNDX', 'DBC', 'GLDM', 'COPX', 'USO', 'CORN', 'UNG', 'URA', 'LIT', 'VOO', 'IWM', 'IUSG', 'IUSV', 'QQQ', 'NOBL', 'EEM', 'EFA', 'FXI', 'VGK', 'XLK', 'SOXX', 'SKYY', 'ICLN', 'XLE', 'XLP', 'XLV', 'IYR']
