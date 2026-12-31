"""Session helpers shared by the UI screens."""
from __future__ import annotations

import streamlit as st

from connectors.data_normalizer import Dataset, combine_datasets


def active_dataset() -> Dataset | None:
    """Combine whatever sources the user has loaded in this session (sign-in, archive, demo)."""
    parts = [st.session_state.get(k) for k in ("ds_api", "ds_local", "ds_export", "ds_demo")]
    parts = [p for p in parts if p is not None]
    if not parts:
        return None
    key = tuple(id(p) for p in parts)
    cached = st.session_state.get("_ds_cache")
    if cached and cached[0] == key:
        return cached[1]
    ds = combine_datasets(*parts) if len(parts) > 1 else parts[0]
    st.session_state["_ds_cache"] = (key, ds)
    return ds
