from classes import PortfolioConstraint


mock_constraints: list[PortfolioConstraint] = [
        {
            "constraint": "asset_weight",
            "description": "Limit each ETF to 20% of the portfolio.",
            "operator": "<=",
            "value": 20,
            "applied_to": ["etfs"],
        },
        {
            "constraint": "category_weight",
            "description": "Allocate at least 20% of the portfolio to bonds.",
            "operator": ">=",
            "value": 0.2,
            "applied_to": ["etfs"],
            "category": "Bonds",
        },
    ]