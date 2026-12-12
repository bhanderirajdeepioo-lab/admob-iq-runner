from admob_iq.fetch import ga4_attrset_probe as p


def test_one_property_is_read_and_only_the_settings_are_kept():
    seen = []

    class R:
        status_code = 200

        def json(self):
            return {"name": "properties/1/attributionSettings", "otherConversionEventLookbackWindow": "X_90_DAYS"}

    def get(url, headers, timeout):
        seen.append((url, sorted(headers)))
        return R()
    assert p.read_one("1", "t", get) == {"http": 200, "otherConversionEventLookbackWindow": "X_90_DAYS"}
    assert seen == [("https://analyticsadmin.googleapis.com/v1alpha/properties/1/attributionSettings", ["Authorization"])]
    R.status_code = 403
    assert p.read_one("1", "t", get) == {"http": 403}
