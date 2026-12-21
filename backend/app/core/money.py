def rupees(paise: int) -> float:
    """Convert to rupees for display. All sums are done in paise."""
    return paise / 100


def show_rupees(paise: int) -> str:
    """Write an amount for people to read, such as "₹2,150" or "₹99.50"."""
    return f"₹{rupees(paise):,.2f}".removesuffix(".00")
