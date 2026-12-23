"""Open the app with different filters and settings and make sure nothing breaks."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).parent.parent / "app.py")


@pytest.mark.parametrize("region, products", [([], []), (["EU"], []), (["UK"], ["Bands"]), (["Middle East"], ["WHOOP Life"])])
def test_filters(region, products):
    app = AppTest.from_file(APP, default_timeout=60).run()
    app.multiselect[0].set_value(region)
    app.multiselect[2].set_value(products)
    app.run()
    assert not app.exception


@pytest.mark.parametrize("slider, value", [("Weeks for a new order to arrive", 8), ("Devices sold per store per week", 4.0),
                                           ("Devices sold per store per week", 0.2), ("Weeks for a reorder to reach stores", 6),
                                           ("Share of the discount WHOOP pays for", 100), ("Demand we want to meet", 99)])
def test_sliders(slider, value):
    app = AppTest.from_file(APP, default_timeout=60).run()
    next(s for s in app.slider if s.label == slider).set_value(value).run()
    assert not app.exception
