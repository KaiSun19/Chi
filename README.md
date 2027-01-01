# Chi
Agent orchestrated flow for investment allocation using python

Install dependencies with `pip install -r requirements.txt` and configure the
API keys used by the models and data providers in a `.env` file. Run
`python main.py` from the repository root.

The allocator reads trusted five-year price pickles from
`mock_data/etf_5y_close_prices.pkl` and `mock_data/spy_5y_close_prices.pkl`.
`IS_TESTING` in `constants.py` selects the local FRED fixture; the models and
the Sharpe-ratio risk-free-rate lookup still make external calls.

Product exposure uses individually reported, single-dimension "net product
sales" rows from the latest 10-K income statement. Shares are fractions of
consolidated annual revenue. Pass the currency into `create_business_exposure`;
`get_currency_for_country(profile.country)` maps US, CA and GB to their
currencies, returning `None` for unknown countries. This map is an approximation:
a company's filing currency may differ from its country, and no currency
conversion or verification is performed.
