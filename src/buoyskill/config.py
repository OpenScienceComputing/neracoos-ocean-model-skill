"""What is compared: buoys, period, model runs, and the buoy data that are left out."""
import pandas as pd

# latitude, longitude
STATIONS = {
    "A01": (42.5231, -70.5663),
    "B01": (43.1794, -70.4267),
    "E01": (43.7148, -69.3578),
    "F01": (44.0555, -68.9982),
    "I01": (44.1024, -68.1129),
    "M01": (43.4907, -67.8798),
}

# Buoy data are used over this period. It starts with the first STOFS-3D run on NOAA's current mesh.
START, END = pd.Timestamp("2026-08-16"), pd.Timestamp("2027-01-01 12:00")

# First and last run used from each store. Fixing the last run keeps the results from changing as the stores grow.
RUNS = {
    "ECCOFS": ("2026-08-08", "2026-12-27"),
    "STOFS-3D": ("2026-08-17", "2026-12-31"),
}

# Buoy data that are wrong although every value passes the provider's quality control.
# {variable: {station: [(start, end), ...]}}
BAD_DATA = {
    "current": {
        # 2 m meter reads 3 cm/s in late June and over 110 cm/s in December; the 10 m ADCP reads 16-19 cm/s
        "B01": [(START, END)],
    },
    "salinity": {
        # about 29 at 1 m while 10 m and 20 m read 32.6, then a jump of +3.3 in 30 minutes
        "M01": [("2026-10-01", "2026-10-12")],
        # short spikes
        "F01": [("2026-12-10 22:00", "2026-12-11 02:30")],
        "B01": [("2026-09-05 06:30", "2026-09-05 08:00")],
    },
}
