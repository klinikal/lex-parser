"""A recorded set of gateway calls, for proving two read paths answer identically.

`build_calls()` reads the adapters directly (never the verbs) and returns calls covering all
five verbs and every cached source: a document asked for whole, gated, paged, narrowed to its
first, middle and last unit, a quote that is and is not in it, every kind of reference the
README shows, and multi-term, prefix, quoted and failing searches. `run(calls)` answers each
with the verbs and returns one JSON string per call, so two runs compare byte for byte.
"""

import json

from gateway import registry, verbs

SEARCHES = [
    (["safeguarding"], {}),
    (["safeguarding", "custody", "segregation of client funds"], {}),
    (["client", "clients"], {"source": "uk"}),
    (["crypto"], {}),
    (["crypto", "cryptoactiva", "bank"], {"source": "nl"}),
    (["bank", "wft"], {"source": "nl", "limit": 5}),
    (["Next steps"], {"source": "guidance", "limit": 5}),
    (['say "hello"'], {}),
    (["the"], {"limit": 3}),
    (["the"], {"limit": 100}),
    (["bank"], {"limit": 50}),
    (["onder"], {"source": "se"}),
    (["zzzzqqqq"], {}),
    # one word, narrowed to a source that does not search by prefix: nothing may be matched by prefix
    (["safe"], {"source": "uk"}),
    (["crypto"], {"source": "uk"}),
    (["crypto"], {"source": "fca", "limit": 3}),
    (["the"], {"source": "se", "limit": 20}),
    (["liquidity", "own funds"], {"source": "eu", "limit": 7}),
    (["Wwft"], {"source": "nl"}),
    ([], {}),
    (["x"], {"source": "nowhere"}),
    # narrowed by document, jurisdiction, issuer and their combinations (the made-up and the real corpus each
    # answer some of these with hits and the rest with the refusal that names what was asked)
    (["client money", "safeguarding"], {"document": "uksi/2099/1", "limit": 5}),
    (["safeguarding"], {"document": ["uksi/2099/1", "uksi/2099/2"], "limit": 3}),
    (["crypto"], {"document": "mica", "limit": 5}),
    (["crypto"], {"document": ["mica", "gdpr"], "jurisdiction": "eu", "source": "eu"}),
    (["risk"], {"document": "JMLSG Part I", "limit": 5}),
    (["safeguarding"], {"jurisdiction": "uk", "limit": 8}),
    (["safeguarding"], {"jurisdiction": ["eu", "uk"], "limit": 5}),
    (["safeguarding"], {"document": ["gdpr", "uksi/2017/692"], "limit": 5}),
    (["the"], {"jurisdiction": "uk", "limit": 300}),
    (["safeguarding"], {"document": "gdpr art 5"}),
    (["safeguarding", "custody"], {"jurisdiction": ["UK", "nl"], "limit": 5}),
    (["bank", "wft"], {"jurisdiction": "Netherlands", "limit": 5}),
    (["risk"], {"jurisdiction": "European Union", "source": "guidance", "limit": 5}),
    (["risk"], {"issuer": ["EBA", "jmlsg"], "limit": 6}),
    (["risk"], {"jurisdiction": "uk", "issuer": "jmlsg", "limit": 5}),
    (["safeguarding"], {"jurisdiction": "se", "issuer": "eba"}),
    (["safeguarding"], {"document": "mica", "jurisdiction": "uk"}),
    (["safeguarding"], {"document": "no such reference anywhere"}),
    (["safeguarding"], {"jurisdiction": "narnia"}),
    (["safeguarding"], {"issuer": "sec"}),
    (["safeguarding"], {"document": []}),
    # narrowed by layer, alone and with every other filter; an unknown value is refused
    (["safeguarding"], {"layer": "rules", "limit": 8}),
    (["safeguarding", "custody"], {"layer": ["legislation", "guidance"], "limit": 6}),
    (["risk"], {"layer": "guidance", "issuer": "jmlsg", "limit": 5}),
    (["risk"], {"layer": "rules", "jurisdiction": "se", "limit": 5}),
    (["the"], {"layer": "legislation", "source": ["se", "uk"], "limit": 300}),
    (["the"], {"layer": ["Rules"], "document": "mica", "limit": 5}),
    (["bank", "wft"], {"layer": "legislation", "source": "nl", "limit": 5}),
    (["safeguarding"], {"layer": "binding"}),
    (["safeguarding"], {"layer": []}),
    # facets count the whole matched set: the prefix and defined-term fill of a Dutch search, and a wide search narrowed to few
    (["crypto"], {"jurisdiction": "nl", "limit": 2}),
    (["bank", "wft"], {"source": "nl", "layer": "legislation", "limit": 1}),
    (["the"], {"document": ["mica", "gdpr"], "limit": 2}),
    (["customer"], {"limit": 1}),
    # a hit says where it stands (heading, within) in every source that has divisions; the FCA gap is named unless documents are
    (["client money"], {"source": "au", "limit": 3}),
    (["bank"], {"source": "ca", "limit": 3}),
    (["money laundering"], {"source": "ie", "limit": 3}),
    (["bank"], {"source": "nl", "limit": 3}),
    (["kap"], {"source": "se", "limit": 3}),
    (["annex"], {"source": "eu", "limit": 5}),
    (["schedule"], {"source": "uk", "limit": 5}),
    (["client money"], {"source": "fca", "limit": 2}),
    (["client money"], {"jurisdiction": "uk", "layer": "rules", "limit": 2}),
    # ESMA provisions in the answer (the disclaimer travels with them): alone, among other publishers, and none
    (["crypto-asset"], {"issuer": "esma", "limit": 2}),
    (["risk"], {"source": "guidance", "limit": 8}),
    (["risk"], {"issuer": ["EBA", "ESMA"], "limit": 6}),
    # mode "auto": a citation, a phrase, words in any order, a prefix, nothing; a citation outside the filters; the filters inside each leg
    (["COBS 4.12A.1"], {"mode": "auto"}),
    (["Wft 3:17a"], {"mode": "auto", "limit": 4}),
    (["JMLSG Part I, paragraph 5.3.12"], {"mode": "auto", "limit": 5}),
    (["FFFS 2017:2"], {"mode": "auto", "limit": 3}),
    (["Wft 3:17a"], {"mode": "auto", "jurisdiction": "uk"}),
    (["Wft 3:17a"], {"mode": "auto", "layer": "rules"}),
    (["COBS 4.12A.1", "Wft 3:17a"], {"mode": "auto"}),
    (["client money"], {"mode": "auto", "limit": 5}),
    (["money client"], {"mode": "auto", "limit": 5}),
    (["custody segregation"], {"mode": "auto", "jurisdiction": "uk", "layer": "rules", "limit": 4}),
    (["crypto"], {"mode": "auto", "limit": 3}),
    (["crypto", "bank wft"], {"mode": "auto", "source": "nl", "limit": 3}),
    (["zzzzqqqq"], {"mode": "auto"}),
    (["zzzz qqqq"], {"mode": "auto", "document": "mica"}),
    (["the"], {"mode": "auto", "limit": 3}),
    (["customer"], {"mode": "auto", "limit": 3}),
    (["safeguarding"], {"mode": "default"}),
    # very common words (issue 85): refused, searched exactly because a word is distinctive, a quoted phrase run as written,
    # a list with one usable query, the all-words leg without them, and the scope the shares are read from
    (["of the"], {}),
    (["shall not"], {"limit": 3}),
    (['"shall not"'], {"limit": 3}),
    (['"of the"'], {"limit": 3}),
    (['"and or"'], {"limit": 3}),
    (["duty of care"], {"limit": 3}),
    (["the", "safeguarding"], {"limit": 3}),
    (["the"], {"document": "mica"}),
    (["crypto"], {"document": "mica", "limit": 3}),
    (["och"], {"source": "se"}),
    (["och att"], {"source": "se"}),
    (['"och att"'], {"source": "se", "limit": 3}),
    (["de het"], {"source": "nl"}),
    (['"de het"'], {"source": "nl", "limit": 3}),
    (["client money"], {"source": "fca"}),
    (["the money"], {"mode": "auto", "limit": 3}),
    (["money the"], {"mode": "auto", "limit": 3}),
    (["the of"], {"mode": "auto"}),
    (['"shall not"'], {"mode": "auto", "limit": 3}),
    (["client the"], {"mode": "auto", "source": "uk", "limit": 3}),
    (["safeguarding"], {"mode": "fuzzy"}),
]
REFS = [
    "Regulation (EU) 2023/1114", "mica", "uksi/2017/752", "COBS 4.12A.1", "FFFS 2017:2",
    "Lag (2017:630) om åtgärder mot penningtvätt", "C2006A00169", "S.I. No. 6 of 2018",
    "Wft 3:17a", "Wft artikel 3:17", "BWBR0020368", "SOR/2002-184", "EBA/GL/2022/15, paragraph 14",
    "ESMA35-43-3448, paragraph 19(b)", "PS25/12, paragraph 2.1", "JMLSG Part I, paragraph 5.3.12",
    "Data Protection Act 2018", "Regulation (EU) 2019/2088", "what is the meaning of life",
]


def _pick(units):
    """First, middle and last unit of a document (by id), the narrowest asks worth recording."""
    chosen = {0, len(units) // 2, len(units) - 1}
    return [units[i] for i in sorted(chosen)]


def build_calls():
    calls = [("sources", {})]
    for queries, kwargs in SEARCHES:
        calls.append(("search", {"queries": queries, **kwargs}))
    for ref in REFS:
        calls += [("get", {"ref": ref, "limit": 5}), ("get", {"ref": ref}), ("validate", {"citation": ref})]
    calls.append(("get", {"ref": "uksi/2017/752", "granularity": "document", "limit": 2}))
    for name, adapter in registry.ADAPTERS.items():
        for document_id in adapter.documents():
            try:
                units = adapter.provisions(document_id)
            except Exception:
                units = None
            base = {"ref": document_id, "source": name}
            calls += [
                ("get", {**base, "limit": 3}),
                ("get", {**base, "limit": 4, "offset": 2}),
                ("get", dict(base)),
                ("get", {**base, "limit": 0} if units and len(units) < 400 else {**base, "limit": 1}),
                ("get", {**base, "provision": "no such provision"}),
                ("validate", {"citation": document_id, "source": name}),
                ("validate", {"citation": document_id, "source": name, "quote": "no such text anywhere zzq"}),
            ]
            if name == "uk" and units:
                calls.append(("get", {**base, "granularity": "document", "limit": 1}))
            for unit in _pick(units or []):
                text = " ".join((unit.get("text") or "").split())
                for selector in (unit["id"], unit["label"]):
                    calls.append(("get", {**base, "provision": selector, "limit": 0}))
                    calls.append(("validate", {"citation": document_id, "source": name, "provision": selector}))
                    if len(text) > 30:
                        quote = text[5:40]
                        calls.append(("validate", {"citation": document_id, "source": name,
                                                   "provision": selector, "quote": quote}))
                if len(text) > 30:
                    calls.append(("validate", {"citation": document_id, "source": name, "quote": text[:35]}))
                    calls.append(("validate", {"citation": document_id, "source": name, "quote": text[3:30].upper()}))
            if "define" in adapter.CAPABILITIES:
                try:
                    entries = adapter.definitions(document_id)
                except Exception:
                    entries = []
                for entry in entries[:3] + entries[-1:]:
                    calls.append(("define", {"term": entry["term"]}))
                    calls.append(("define", {"term": entry["term"].upper(), "source": name}))
                    for alias in entry.get("aliases", [])[:1]:
                        calls.append(("define", {"term": alias}))
    calls += [("define", {"term": "crypto-asset"}), ("define", {"term": "client"}),
              ("define", {"term": "client", "source": "fca"}), ("define", {"term": "zzzz"}),
              ("define", {"term": "x", "source": "nowhere"}),
              ("validate", {"citation": "mica", "quote": "   "})]
    seen, unique = set(), []
    for call in calls:  # the same call twice proves nothing more
        key = json.dumps(call, sort_keys=True, default=str)
        if key not in seen:
            seen.add(key)
            unique.append(call)
    return unique


def run(calls):
    """One JSON string per call: the envelope, or the exception text if a verb ever raised."""
    answers = []
    for verb, kwargs in calls:
        function = verbs.list_sources if verb == "sources" else getattr(verbs, verb)
        try:
            answers.append(json.dumps(function(**kwargs), ensure_ascii=False))
        except Exception as error:  # the gateway never raises: record it so a difference shows
            answers.append(f"RAISED {type(error).__name__}: {error}")
    return answers
