"""GSTIN rules: the format, the check character and the state codes."""

import re

CHARACTERS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
# 2-digit state, 10-character PAN, entity number, the letter Z, check character.
GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
GSTIN_IN_TEXT = re.compile(r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")

STATE_CODES = {
    "01": "Jammu and Kashmir",
    "02": "Himachal Pradesh",
    "03": "Punjab",
    "04": "Chandigarh",
    "05": "Uttarakhand",
    "06": "Haryana",
    "07": "Delhi",
    "08": "Rajasthan",
    "09": "Uttar Pradesh",
    "10": "Bihar",
    "11": "Sikkim",
    "12": "Arunachal Pradesh",
    "13": "Nagaland",
    "14": "Manipur",
    "15": "Mizoram",
    "16": "Tripura",
    "17": "Meghalaya",
    "18": "Assam",
    "19": "West Bengal",
    "20": "Jharkhand",
    "21": "Odisha",
    "22": "Chhattisgarh",
    "23": "Madhya Pradesh",
    "24": "Gujarat",
    "26": "Dadra and Nagar Haveli and Daman and Diu",
    "27": "Maharashtra",
    "29": "Karnataka",
    "30": "Goa",
    "31": "Lakshadweep",
    "32": "Kerala",
    "33": "Tamil Nadu",
    "34": "Puducherry",
    "35": "Andaman and Nicobar Islands",
    "36": "Telangana",
    "37": "Andhra Pradesh",
    "38": "Ladakh",
}


def check_character(first_fourteen: str) -> str:
    """Return the 15th GSTIN character for the first 14 (a mod-36 checksum)."""
    total = 0
    for position, character in enumerate(first_fourteen):
        factor = 1 if position % 2 == 0 else 2
        product = CHARACTERS.index(character) * factor
        total += product // 36 + product % 36
    return CHARACTERS[(36 - total % 36) % 36]


def is_valid_gstin(gstin: str) -> bool:
    """True when the format, the state code and the check character are all right."""
    if not GSTIN_PATTERN.match(gstin):
        return False
    if gstin[:2] not in STATE_CODES:
        return False
    return check_character(gstin[:14]) == gstin[14]


def find_gstins(text: str) -> list[str]:
    """Return every GSTIN-shaped string in the text, valid or not, in order."""
    return GSTIN_IN_TEXT.findall(text)
