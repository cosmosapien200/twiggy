"""Writes numbers as English words, for Genie's voice. In a Hindi or Tamil sentence it would read
digits in that language, and people here mostly say prices in English."""

import re

ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen"
).split()
TENS = ". . twenty thirty forty fifty sixty seventy eighty ninety".split()
SCALES = [(10**7, "crore"), (10**5, "lakh"), (1000, "thousand"), (100, "hundred")]

# Not times, such as 10:30, and not digits inside a word
NUMBER = re.compile(r"(₹\s?)?(?<![\d:.,A-Za-z])(\d+(?:,\d+)*)(?:\.(\d+))?(?![\d:]|[A-Za-z])")

SENTENCE_START = re.compile(r"(?:^|(?<=[.!?।] ))[a-z]")


def say_numbers(text: str) -> str:
    """A plain 1 is left alone, because "ek" and "oru" sound right."""

    def say(match: re.Match[str]) -> str:
        rupees, whole, decimals = match.groups()
        number = int(whole.replace(",", ""))
        if number >= 10**9:
            return match[0]
        if rupees:
            said = f"{in_words(number)} {'rupee' if number == 1 else 'rupees'}"
            paise = int((decimals or "0").ljust(2, "0")[:2])
            return f"{said} {in_words(paise)} paise" if paise else said
        if decimals:
            return f"{in_words(number)} point {' '.join(ONES[int(digit)] for digit in decimals)}"
        return match[0] if number == 1 else in_words(number)

    # A small letter after "As you wish!" makes the voice run on without a pause.
    return SENTENCE_START.sub(lambda start: start[0].upper(), NUMBER.sub(say, text))


def in_words(number: int) -> str:
    for size, name in SCALES:
        if number >= size:
            rest = f" {in_words(number % size)}" if number % size else ""
            return f"{in_words(number // size)} {name}{rest}"
    if number < 20:
        return ONES[number]
    return TENS[number // 10] + (f" {ONES[number % 10]}" if number % 10 else "")
