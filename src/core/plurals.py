# ---------------------------------------------------------------------------
# A sentence about a count only the browser knows, sent as one form per plural category.
# app.js pluralPick chooses the form with Intl.PluralRules, in the page's language.
# ---------------------------------------------------------------------------

# A sample count per CLDR plural category: right for English and Slovak, check it when adding a language.
_SAMPLES = (("one", 1), ("few", 2), ("many", 5), ("other", 5))


def forms(sentence):
    return {category: sentence(n) for category, n in _SAMPLES}
