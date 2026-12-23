import random

from understudy.jobs.gst_invoice.generator import make_gstin
from understudy.jobs.gst_invoice.gstin import check_character, find_gstins, is_valid_gstin

# Real GSTINs published as examples; their check characters are known to be right.
PUBLISHED_GSTINS = ["27AAPFU0939F1ZV", "29AAGCB7383J1Z4"]


def test_published_gstins_are_valid() -> None:
    for gstin in PUBLISHED_GSTINS:
        assert is_valid_gstin(gstin)


def test_check_character_matches_published_gstins() -> None:
    for gstin in PUBLISHED_GSTINS:
        assert check_character(gstin[:14]) == gstin[14]


def test_wrong_check_character_is_invalid() -> None:
    assert not is_valid_gstin("27AAPFU0939F1ZW")


def test_one_changed_digit_is_invalid() -> None:
    assert not is_valid_gstin("27AAPFU0938F1ZV")


def test_unknown_state_code_is_invalid_even_with_right_checksum() -> None:
    first_fourteen = "99AAPFU0939F1Z"
    assert not is_valid_gstin(first_fourteen + check_character(first_fourteen))


def test_bad_format_is_invalid() -> None:
    assert not is_valid_gstin("27aapfu0939f1zv")
    assert not is_valid_gstin("27AAPFU0939F1Z")
    assert not is_valid_gstin("27AAPFU0939F1AV")


def test_find_gstins_in_text() -> None:
    text = "Seller GSTIN: 27AAPFU0939F1ZV, buyer 29AAGCB7383J1Z4."
    assert find_gstins(text) == PUBLISHED_GSTINS


def test_generated_gstins_are_always_valid() -> None:
    rng = random.Random(7)
    for state_code in ["27", "29", "07", "33"]:
        for _ in range(50):
            gstin = make_gstin(rng, state_code)
            assert is_valid_gstin(gstin)
            assert gstin.startswith(state_code)
