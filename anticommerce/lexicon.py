"""Lexicon, synonym mappings, and Hinglish/English number-price parsers.

All normalization maps are pure Python standard-library dictionaries and helper
functions designed for streaming left-to-right token consumption.
"""

from __future__ import annotations

import re
from typing import Optional

# Canonical filter keys expected by DATA/evaluate.py and DATA/search.py.
SLOT_ORDER = ("category", "colour", "size", "brand", "max_price")

# Single-token punctuation trimming while keeping internal hyphens, decimals,
# and currency markers like "₹1,500" or "0.8k" intact.
EDGE_PUNCT = ".,?!:;()[]\"'"

# Multi-word category phrases mapped (prev_token, curr_token) -> canonical category.
TWO_WORD_CATEGORIES: dict[tuple[str, str], str] = {
    ("running", "shoes"): "running shoes",
    ("running", "shoe"): "running shoes",
    ("running", "sneakers"): "running shoes",
    ("running", "sneaker"): "running shoes",
    ("jogging", "shoes"): "running shoes",
    ("jogging", "shoe"): "running shoes",
    ("jogging", "sneakers"): "running shoes",
    ("jogging", "sneaker"): "running shoes",
    ("casual", "shoes"): "sneakers",
    ("casual", "shoe"): "sneakers",
    ("casual", "sneakers"): "sneakers",
    ("casual", "sneaker"): "sneakers",
    ("casual", "shirt"): "shirts",
    ("casual", "shirts"): "shirts",
    ("formal", "shirt"): "shirts",
    ("formal", "shirts"): "shirts",
    ("hooded", "sweatshirt"): "hoodies",
    ("hooded", "sweatshirts"): "hoodies",
    ("track", "pants"): "track pants",
    ("track", "pant"): "track pants",
    ("track", "suit"): "track pants",
    ("sweat", "pants"): "track pants",
    ("sweat", "pant"): "track pants",
    ("t", "shirt"): "t-shirts",
    ("t", "shirts"): "t-shirts",
    ("bag", "pack"): "backpacks",
    ("bag", "packs"): "backpacks",
    ("school", "bag"): "backpacks",
    ("laptop", "bag"): "backpacks",
    ("wrist", "watch"): "watches",
    ("wrist", "watches"): "watches",
    ("flip", "flops"): "sandals",
    ("flip", "flop"): "sandals",
    ("baseball", "cap"): "caps",
    ("baseball", "caps"): "caps",
}

# Three-word category phrases (checked before 2-word/1-word matches).
THREE_WORD_CATEGORIES: dict[tuple[str, str, str], str] = {
    ("pair", "of", "jeans"): "jeans",
    ("pair", "of", "denims"): "jeans",
    ("pair", "of", "shoes"): "sneakers",
    ("pair", "of", "sneakers"): "sneakers",
    ("pair", "of", "sandals"): "sandals",
}

# First words that can start a multi-word category phrase.
CATEGORY_PREFIX_WORDS: set[str] = {
    pair[0] for pair in TWO_WORD_CATEGORIES
} | {"pair"}

# Single-word category forms -> canonical catalogue category.
SINGLE_WORD_CATEGORIES: dict[str, str] = {
    "backpack": "backpacks",
    "backpacks": "backpacks",
    "bagpack": "backpacks",
    "bagpacks": "backpacks",
    "rucksack": "backpacks",
    "rucksacks": "backpacks",
    "cap": "caps",
    "caps": "caps",
    "topi": "caps",
    "dress": "dresses",
    "dresses": "dresses",
    "gown": "dresses",
    "headphone": "headphones",
    "headphones": "headphones",
    "headset": "headphones",
    "headsets": "headphones",
    "earphone": "headphones",
    "earphones": "headphones",
    "hoodie": "hoodies",
    "hoodies": "hoodies",
    "sweatshirt": "hoodies",
    "sweatshirts": "hoodies",
    "pullover": "hoodies",
    "jacket": "jackets",
    "jackets": "jackets",
    "windcheater": "jackets",
    "jean": "jeans",
    "jeans": "jeans",
    "denim": "jeans",
    "denims": "jeans",
    "kurta": "kurtas",
    "kurtas": "kurtas",
    "kurti": "kurtas",
    "kurtis": "kurtas",
    "runner": "running shoes",
    "runners": "running shoes",
    "sandal": "sandals",
    "sandals": "sandals",
    "slide": "sandals",
    "slides": "sandals",
    "floater": "sandals",
    "floaters": "sandals",
    "slipper": "sandals",
    "slippers": "sandals",
    "chappal": "sandals",
    "chappals": "sandals",
    "shirt": "shirts",
    "shirts": "shirts",
    "sneaker": "sneakers",
    "sneakers": "sneakers",
    "t-shirt": "t-shirts",
    "t-shirts": "t-shirts",
    "tshirt": "t-shirts",
    "tshirts": "t-shirts",
    "tee": "t-shirts",
    "tees": "t-shirts",
    "trackpant": "track pants",
    "trackpants": "track pants",
    "jogger": "track pants",
    "joggers": "track pants",
    "sweatpant": "track pants",
    "sweatpants": "track pants",
    "wallet": "wallets",
    "wallets": "wallets",
    "purse": "wallets",
    "batua": "wallets",
    "watch": "watches",
    "watches": "watches",
    "wristwatch": "watches",
    "ghadi": "watches",
}

# Compound colour pairs: ("navy", "blue") must stay "navy", NOT become "blue".
TWO_WORD_COLOURS: dict[tuple[str, str], str] = {
    ("navy", "blue"): "navy",
    ("olive", "green"): "olive",
    ("off", "white"): "white",
    ("light", "grey"): "grey",
    ("light", "gray"): "grey",
    ("dark", "grey"): "grey",
    ("dark", "gray"): "grey",
    ("sky", "blue"): "blue",
    ("light", "blue"): "blue",
    ("royal", "blue"): "blue",
    ("jet", "black"): "black",
    ("dark", "green"): "green",
    ("light", "green"): "green",
}

# Single-word colour names, US/UK spellings, common synonyms, and Hinglish.
SINGLE_WORD_COLOURS: dict[str, str] = {
    "beige": "beige",
    "cream": "beige",
    "badami": "beige",
    "black": "black",
    "kaala": "black",
    "kala": "black",
    "kaali": "black",
    "kali": "black",
    "blue": "blue",
    "neela": "blue",
    "nila": "blue",
    "neeli": "blue",
    "brown": "brown",
    "bhura": "brown",
    "bhoora": "brown",
    "bhuri": "brown",
    "gold": "gold",
    "golden": "gold",
    "sunehra": "gold",
    "sunehri": "gold",
    "green": "green",
    "hara": "green",
    "hari": "green",
    "grey": "grey",
    "gray": "grey",
    "charcoal": "grey",
    "sleti": "grey",
    "slati": "grey",
    "maroon": "maroon",
    "burgundy": "maroon",
    "wine": "maroon",
    "jamuni": "maroon",
    "navy": "navy",
    "olive": "olive",
    "mehendi": "olive",
    "pink": "pink",
    "gulabi": "pink",
    "gulaabi": "pink",
    "red": "red",
    "laal": "red",
    "lal": "red",
    "silver": "silver",
    "silvery": "silver",
    "chandi": "silver",
    "tan": "tan",
    "khaki": "tan",
    "camel": "tan",
    "white": "white",
    "safed": "white",
    "safaid": "white",
    "yellow": "yellow",
    "peela": "yellow",
    "pila": "yellow",
    "peeli": "yellow",
}

# Multi-word apparel sizes -> canonical size string.
TWO_WORD_SIZES: dict[tuple[str, str], str] = {
    ("extra", "small"): "XS",
    ("extra", "large"): "XL",
    ("double", "xl"): "XXL",
    ("double", "xxl"): "XXL",
}

THREE_WORD_SIZES: dict[tuple[str, str, str], str] = {
    ("double", "extra", "large"): "XXL",
}

# Unambiguous single-word apparel sizes.
APPAREL_SIZE_WORDS: dict[str, str] = {
    "xs": "XS",
    "xl": "XL",
    "xxl": "XXL",
    "2xl": "XXL",
    "xxxl": "XXL",
    "small": "S",
    "medium": "M",
    "large": "L",
}

# Single-letter apparel sizes (checked carefully via casing or size context).
SINGLE_LETTER_SIZES: dict[str, str] = {
    "s": "S",
    "m": "M",
    "l": "L",
}

# Words that unambiguously introduce or trail a size.
SIZE_PREFIX_MARKERS: set[str] = {"size", "uk", "waist"}
SIZE_SUFFIX_MARKERS: set[str] = {"size", "uk", "waist", "number"}

# Valid numeric sizes across footwear (6..11) and jeans waist (28..36).
VALID_NUMERIC_SIZES: set[int] = {6, 7, 8, 9, 10, 11, 28, 30, 32, 34, 36}

# English + Hinglish number words for both sizes and prices.
NUMBER_WORDS: dict[str, int] = {
    # Zero & units (English + Hindi)
    "zero": 0,
    "one": 1,
    "ek": 1,
    "two": 2,
    "do": 2,
    "three": 3,
    "teen": 3,
    "four": 4,
    "chaar": 4,
    "char": 4,
    "five": 5,
    "paanch": 5,
    "panch": 5,
    "six": 6,
    "chhe": 6,
    "che": 6,
    "chhah": 6,
    "seven": 7,
    "saat": 7,
    "sat": 7,
    "eight": 8,
    "aath": 8,
    "ath": 8,
    "nine": 9,
    "nau": 9,
    "no_hindi_unused": 9,  # "no" is handled as correction cue, not number 9
    "ten": 10,
    "das": 10,
    # Teens (English + Hindi)
    "eleven": 11,
    "gyarah": 11,
    "gyara": 11,
    "twelve": 12,
    "barah": 12,
    "bara": 12,
    "thirteen": 13,
    "terah": 13,
    "tera": 13,
    "fourteen": 14,
    "chaudah": 14,
    "fifteen": 15,
    "pandrah": 15,
    "pandra": 15,
    "sixteen": 16,
    "solah": 16,
    "sola": 16,
    "seventeen": 17,
    "satrah": 17,
    "satra": 17,
    "eighteen": 18,
    "atharah": 18,
    "attharah": 18,
    "nineteen": 19,
    "unnis": 19,
    "unees": 19,
    # Tens & common Hindi values
    "twenty": 20,
    "bees": 20,
    "pachis": 25,
    "pachchis": 25,
    "atthais": 28,
    "thirty": 30,
    "tees": 30,
    "battis": 32,
    "chautis": 34,
    "chhattis": 36,
    "forty": 40,
    "chalis": 40,
    "chaalis": 40,
    "fortyfive": 45,
    "fifty": 50,
    "pachaas": 50,
    "pachas": 50,
    "sixty": 60,
    "saath": 60,
    "seventy": 70,
    "sattar": 70,
    "eighty": 80,
    "assi": 80,
    "ninety": 90,
    "nabbe": 90,
}

# Hindi fractional prefixes: "saadhe teen hazaar" = 3.5 * 1000 = 3500.
FRACTION_PREFIX_WORDS: dict[str, float] = {
    "dedh": 1.5,
    "derh": 1.5,
    "dhai": 2.5,
    "dhaai": 2.5,
}
FRACTION_OFFSET_WORDS: dict[str, float] = {
    "saadhe": 0.5,
    "sadhe": 0.5,
    "saade": 0.5,
    "sawa": 0.25,
    "sava": 0.25,
    "paune": -0.25,
}

SCALE_WORDS: dict[str, int] = {
    "hundred": 100,
    "sau": 100,
    "so": 100,
    "thousand": 1000,
    "hazaar": 1000,
    "hazar": 1000,
    "hajar": 1000,
    "k": 1000,
}

# Words introducing a maximum-price expression.
BUDGET_INTRO_SINGLE: set[str] = {
    "under",
    "below",
    "within",
    "max",
    "maximum",
    "budget",
    "upto",
    "rs",
    "inr",
    "₹",
}
BUDGET_INTRO_TWO: set[tuple[str, str]] = {
    ("up", "to"),
    ("less", "than"),
    ("at", "most"),
    ("for", "under"),
    ("for", "below"),
}
BUDGET_INTRO_THREE: set[tuple[str, str, str]] = {
    ("not", "more", "than"),
    ("no", "more", "than"),
}

# Hinglish / English words that confirm a preceding number was a budget.
BUDGET_SUFFIX_SINGLE: set[str] = {"tak", "rupees", "rupaye", "inr"}
BUDGET_SUFFIX_TWO: set[tuple[str, str]] = {
    ("se", "kam"),
    ("ke", "andar"),
    ("ke", "neeche"),
    ("ke", "niche"),
    ("ke", "under"),
}

# Correction cues: override only the targeted slot without wiping other slots.
CORRECTION_SINGLE_CUES: set[str] = {
    "oops",
    "sorry",
    "actually",
    "wait",
    "nahi",
    "nahin",
    "matlab",
    "rather",
    "ruko",
    "galti",
}
CORRECTION_TWO_CUES: set[tuple[str, str]] = {
    ("make", "that"),
    ("make", "it"),
    ("change", "that"),
    ("change", "it"),
    ("i", "mean"),
    ("i", "meant"),
    ("or", "rather"),
    ("scratch", "that"),
    ("forget", "that"),
    ("hold", "on"),
    ("my", "bad"),
    ("wait", "no"),
    ("galti", "se"),
}

# Disfluency fillers ignored seamlessly between words.
FILLER_WORDS: set[str] = {"uh", "um", "uhh", "umm", "hmm", "hm"}

# Closing / occasion / politeness cues indicating the constraint list is done.
CLOSING_SINGLE_CUES: set[str] = {"please", "thanks", "chahiye", "milega"}
CLOSING_TWO_CUES: set[tuple[str, str]] = {
    ("thank", "you"),
    ("for", "a"),
    ("for", "my"),
    ("for", "the"),
    ("for", "office"),
    ("for", "work"),
    ("for", "college"),
    ("for", "travel"),
    ("as", "a"),
    ("need", "it"),
    ("nothing", "too"),
    ("if", "you"),
    ("dikhao", "na"),
    ("hai", "kya"),
}

_K_NUM_RE = re.compile(r"^(?:₹|rs\.?)?(\d+(?:,\d+)*(?:\.\d+)?)(k)?$")


def clean_word(raw_word: str) -> tuple[str, str, bool, bool]:
    """Normalize one streamed token.

    Returns:
        ``(lower_clean, raw_stripped, ended_clause, ended_sentence)``
    """
    ended_sentence = raw_word.endswith((".", "?", "!"))
    ended_clause = raw_word.endswith((",", ".", "?", "!", ";", ":"))
    raw_stripped = raw_word.strip(EDGE_PUNCT)
    # Handle currency prefix like "₹1,500" or "Rs.2000" cleanly.
    lower_clean = raw_stripped.lower()
    if lower_clean.startswith("rs.") and len(lower_clean) > 3:
        lower_clean = lower_clean[3:].lstrip(".")
    return lower_clean, raw_stripped, ended_clause, ended_sentence


def parse_numeric_token(token: str) -> Optional[float]:
    """Parse digits with optional commas, decimal point, currency, or ``k`` suffix."""
    t = token.strip(EDGE_PUNCT).lower()
    if not t:
        return None
    if t.startswith("rs."):
        t = t[3:]
    elif t.startswith("rs") and len(t) > 2 and t[2].isdigit():
        t = t[2:]
    elif t.startswith("₹"):
        t = t[1:]
    m = _K_NUM_RE.match(t)
    if not m:
        return None
    num = float(m.group(1).replace(",", ""))
    if m.group(2) == "k":
        num *= 1000.0
    return num


def is_number_like_token(token: str) -> bool:
    """Return True if ``token`` can be part of a multi-word number or price."""
    if parse_numeric_token(token) is not None:
        return True
    return (
        token in NUMBER_WORDS
        or token in FRACTION_PREFIX_WORDS
        or token in FRACTION_OFFSET_WORDS
        or token in SCALE_WORDS
    )


def evaluate_number_phrase(tokens: list[str]) -> Optional[int]:
    """Evaluate a sequence of English/Hindi number words and digits into an integer.

    Supports forms like:
        - ``["1500"]``, ``["1.5k"]``, ``["0.8k"]`` -> 1500, 1500, 800
        - ``["forty", "five", "hundred"]`` -> 4500
        - ``["one", "thousand", "five", "hundred"]`` -> 1500
        - ``["saadhe", "teen", "hazaar"]`` -> 3500
        - ``["dhai", "hazaar"]`` -> 2500
        - ``["pandrah", "sau"]`` -> 1500
    """
    if not tokens:
        return None

    total = 0.0
    current = 0.0
    pending_offset = 0.0
    has_value = False

    for tok in tokens:
        num = parse_numeric_token(tok)
        if num is not None:
            current += num
            has_value = True
            continue

        if tok in FRACTION_PREFIX_WORDS:
            current += FRACTION_PREFIX_WORDS[tok]
            has_value = True
            continue

        if tok in FRACTION_OFFSET_WORDS:
            pending_offset = FRACTION_OFFSET_WORDS[tok]
            has_value = True
            continue

        if tok in NUMBER_WORDS:
            val = float(NUMBER_WORDS[tok])
            if pending_offset != 0.0:
                val += pending_offset
                pending_offset = 0.0
            current += val
            has_value = True
            continue

        if tok in SCALE_WORDS:
            scale = SCALE_WORDS[tok]
            if pending_offset != 0.0:
                # Guard against malformed "saadhe hazaar" without unit.
                current += pending_offset
                pending_offset = 0.0
            if current == 0.0:
                current = 1.0
            if scale == 1000:
                total += current * 1000.0
                current = 0.0
            else:
                current *= 100.0
            has_value = True
            continue

        return None

    if not has_value:
        return None
    if pending_offset != 0.0:
        return None
    return int(round(total + current))
