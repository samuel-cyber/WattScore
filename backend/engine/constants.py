"""Engine-wide constants."""

CO2_KG_PER_LITRE = 2.68
WEEKS_PER_MONTH = 4.33

# Possible causes of drift, always with load first. Never a verdict.
CAUSES = [
    "higher business load or seasonal heat",
    "fuel siphoned or short-delivered",
    "inflated receipts",
    "a fuel leak",
    "a worn or badly serviced engine",
    "adulterated diesel",
    "extra loads connected",
    "hour-meter problems",
]
