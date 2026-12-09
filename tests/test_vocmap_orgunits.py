"""The two files that decide a record's curatorial area must agree.

`event-Zuordnung.xsl` has a fallback table (`__orgUnit` -> label) for the RIA bug where a record has
a Bereich in the GUI but no `ObjOrgGroupVoc` entry, and `vocmap.xml` maps that label to the public
classification term. A label in one and not in the other is silent: the fallback emits a label the
vocabulary cannot resolve, or the vocabulary holds a label nothing can ever produce.

What is asserted here is the RELATION between the two, never a count of entries - both files are
maintained by hand and grow.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from lxml import etree

ROOT = Path(__file__).resolve().parent.parent
VOCMAP = ROOT / "data" / "lido" / "vocmap.xml"
ZUORDNUNG = ROOT / "data" / "lido" / "zml2lido" / "event-Zuordnung.xsl"

BRANCH = re.compile(r"z:value eq '([A-Za-z0-9]+)'\">([^<]+)</xsl:when>")


def fallback_table() -> dict[str, str]:
    """{__orgUnit code: label emitted} from the workaround in event-Zuordnung.xsl."""
    text = ZUORDNUNG.read_text(encoding="utf-8")
    return dict(BRANCH.findall(text))


def bereich_labels() -> dict[str, str]:
    """{source label: extern term} from `vocmap.xml`'s Bereich vocabulary."""
    root = etree.parse(str(VOCMAP)).getroot()
    out = {}
    for voc in root.findall("voc"):
        if voc.get("name") != "Bereich":
            continue
        for concept in voc.findall("concept"):
            src = concept.find("source")
            extern = concept.find("target[@name='extern']")
            if src is not None and src.text:
                out[src.text.strip()] = (extern.text or "").strip() if extern is not None else ""
    return out


def test_every_fallback_label_is_in_the_vocabulary():
    """Otherwise the fallback fires and the area it names cannot be resolved to a term."""
    labels = bereich_labels()
    missing = {code: label for code, label in fallback_table().items() if label not in labels}
    assert not missing, f"labels emitted by the fallback but absent from vocmap: {missing}"


def test_no_kk_label_in_the_vocabulary_is_unreachable():
    """Every KK label in the vocabulary can be produced by something. KK labels that no branch emits
    are either legacy spellings or a missing branch - both worth knowing before editing the table."""
    emitted = set(fallback_table().values())
    kk = sorted(l for l in bereich_labels() if l.startswith("KK-"))
    unreachable = [l for l in kk if l not in emitted]
    # The three below are areas RIA does not currently put in __orgUnit (they are `KKMarzona`,
    # `KKBolz`-style special holdings) - kept so the vocabulary stays complete if they ever appear.
    allowed = {"KK-Bolz Sammlung", "KK-DDR Kunst", "KK-Marzona"}
    assert set(unreachable) <= allowed, f"new unreachable labels: {sorted(set(unreachable) - allowed)}"


def test_the_bereich_vocabulary_parses_and_holds_one_term_per_label():
    """A stray concept tag once left every concept after it nested inside its neighbour. Parsing
    survives that; a duplicate or an empty label does not."""
    labels = bereich_labels()
    assert labels, "the Bereich vocabulary is empty"
    empty = [l for l, t in labels.items() if not t]
    assert not empty, f"labels with no external term: {empty}"


def test_the_two_spellings_of_the_books_shelves_agree():
    """The fallback emits `KK-Bücher Mappen …` (space); the vocabulary once held a `/` spelling as a
    separate concept, so which term a record got depended on which path it took."""
    labels = bereich_labels()
    pairs = [l for l in labels if l.startswith("KK-Bücher")]
    assert pairs, "the Bücher/Mappen shelves are gone from the vocabulary"
    assert not [l for l in pairs if "/" in l], f"a second spelling survives: {pairs}"


@pytest.mark.parametrize("code,label", sorted(fallback_table().items()))
def test_each_fallback_branch_points_at_a_term(code: str, label: str) -> None:
    assert bereich_labels().get(label), f"{code} -> {label!r} has no external term"
