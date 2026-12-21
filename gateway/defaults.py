"""What `search` does when you tell it nothing: written once here, quoted by the MCP instructions and the gateway README
(`tests/test_lex_search.py` fails if either drifts). Change a default in the code and this text follows it."""

from gateway import common_words, forgiving

LIMIT = 20
REASONS = {
    "only_common_words": "every query is made only of common words, so nothing ran",
    "filtered_out": "matches exist, but the filters you gave exclude them (result.unfiltered says how many and where)",
    "not_held": "a cited document is not in the cache (it is not searched; the hint says how to ingest it)",
    "provision_not_found": "the cited document is held, the provision is not",
    "no_act_named": "a provision was cited with no act held here to put it in",
    "one_distinctive_word": "only one word is left once question words are left out; a ranked match needs two",
    "no_token_match": "no cached text has these words (result.unmatched_terms lists them)",
}

TEXT = (
    f"Search defaults: over MCP mode is \"auto\"; in the verb and CLI it is unset (also mode=\"default\", its 1.3.0 name), the plain search of the queries as exact phrases, ORed, best match first, and over MCP mode=\"plain\" opts out. mode=\"auto\" tries, in "
    f"order, citation, phrase, all_words, prefix (Dutch only), embedded (a citation written inside a question), corrected (a word "
    f"held nowhere read as the nearest held word: {forgiving.MIN_TYPO_LENGTH}+ letters, one edit up to seven letters, two beyond) "
    f"and any_words (a ranked looser match on at least two of the rarer words), and the first that matches answers; "
    f"result.answered_by and each hit's match_kind say which, and the last three are looser than the words asked for. "
    f"limit is {LIMIT} (limit=0 counts without listing hits). With no filter, every source, jurisdiction and layer held is searched "
    f"(over MCP, say jurisdiction=\"all\"). Ignored words: {', '.join(common_words.WORDS)}; a query of only these is not run. "
    f"A search that finds nothing, or does not run, carries result.reason ({', '.join(REASONS)}) and a hint naming the next call."
)
