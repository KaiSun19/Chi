import unittest
from datetime import datetime
from unittest.mock import patch

import pandas as pd

import utils


class GetStockPricesTests(unittest.TestCase):
    def test_multiindex_prices_keep_symbols_and_dates_in_correct_levels(self):
        prices = pd.DataFrame(
            [[4.25, 100.0], [4.3, None]],
            index=pd.to_datetime(["2026-12-23", "2026-12-24"], utc=True),
            columns=pd.MultiIndex.from_tuples(
                [("^IRX", "Close"), ("SPY", "Close")],
                names=["Ticker", "Price"],
            ),
        )
        with patch.object(utils.yf, "download", return_value=prices) as download:
            result = utils.get_stock_prices(
                ["^IRX", "SPY"], start_date="2026-12-20", end_date="2026-12-27"
            )

        self.assertEqual(result.index.names, ["symbol", "t"])
        self.assertEqual(result.loc[("^IRX", pd.Timestamp("2026-12-24")), "c"], 4.3)
        self.assertEqual(result.loc[("SPY", pd.Timestamp("2026-12-23")), "c"], 100.0)
        self.assertEqual(len(result), 3)
        download.assert_called_once()

    def test_single_day_before_market_uses_previous_trading_day_lookback(self):
        class Monday(datetime):
            @classmethod
            def today(cls):
                return cls(2026, 12, 28)

        prices = pd.DataFrame(
            [[4.25]],
            index=pd.to_datetime(["2026-12-24"]),
            columns=pd.MultiIndex.from_tuples([("^IRX", "Close")]),
        )
        with (
            patch.object(utils, "datetime", Monday),
            patch.object(utils, "market_session_status", return_value="pre_market"),
            patch.object(utils.yf, "download", return_value=prices) as download,
        ):
            result = utils.get_stock_prices("^IRX", end_date="2026-12-28")

        self.assertEqual(result.loc[("^IRX", pd.Timestamp("2026-12-24")), "c"], 4.25)
        self.assertEqual(download.call_args.kwargs["start"], "2026-12-20")
        self.assertEqual(download.call_args.kwargs["end"], "2026-12-26")


if __name__ == "__main__":
    unittest.main()
