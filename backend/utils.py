import json

import pandas as pd


def df_to_records(df: pd.DataFrame) -> list:
    """DataFrame -> JSON-safe list of dicts (NaN -> null, numpy types -> python)."""
    if df is None or df.empty:
        return []
    return json.loads(df.to_json(orient="records"))


def clean(obj):
    """Round-trip through JSON so numpy scalars / NaN never reach the encoder."""
    return json.loads(json.dumps(obj, default=_default))


def _default(o):
    try:
        import numpy as np
        if isinstance(o, np.generic):
            return o.item()
    except ImportError:
        pass
    return str(o)
