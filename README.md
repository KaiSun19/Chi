# Chi
Agent orchestrated flow for investment allocation using python

Install dependencies with `pip install -r requirements.txt` and configure the
API keys used by the models and data providers in a `.env` file. Run
`python main.py` from the repository root.

The allocator reads trusted five-year price pickles from
`mock_data/etf_5y_close_prices.pkl` and `mock_data/spy_5y_close_prices.pkl`.
`IS_TESTING` in `constants.py` selects the local FRED fixture; the models and
the Sharpe-ratio risk-free-rate lookup still make external calls.
