import pandas as pd

from src.masker import leak_check, mask_address, mask_dob, mask_email, mask_income, mask_name, mask_phone


# Each mask gives exactly the example from the brief.
def test_examples_from_brief():
    assert mask_name("John") == "J***"
    assert mask_email("john.doe@gmail.com") == "j***@gmail.com"
    assert mask_phone("555-123-4567") == "***-***-4567"
    assert mask_address("9035 Oak Avenue, Arlington, VA 22201") == "[MASKED ADDRESS]"
    assert mask_dob("1985-03-15") == "1985-**-**"


# A blank value stays blank after masking.
def test_missing_values_stay_missing():
    for fn in (mask_name, mask_email, mask_phone, mask_address, mask_dob, mask_income):
        assert fn(None) is None


# Incomes land in the right band.
def test_income_bands():
    assert mask_income("49999.99") == "<50k"
    assert mask_income("117447.43") == "100k-150k"
    assert mask_income("250000") == "200k+"


# The leak check finds a real email that was not masked.
def test_leak_check_catches_unmasked_email():
    original = pd.DataFrame({"first_name": ["John"], "last_name": ["Doe"], "address": ["1 Main Street, X"]})
    masked = pd.DataFrame({"first_name": ["J***"], "last_name": ["D***"], "address": ["[MASKED ADDRESS]"],
                           "email": ["john.doe@gmail.com"]})
    assert leak_check(masked, original)["emails"] == 1
