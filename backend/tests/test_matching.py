"""Behaviour the decision model must keep, whatever the tree looks like."""

import pytest

from app.matching import judge
from app.matching.text import canonical, tokenize

OBESITY = ["Adult obesity rate", "obesity", "obese adults", "percent of adults who are obese", "people with a bmi over 30"]
UNINSURED = ["Adults without health insurance", "uninsured", "no health insurance", "people without health coverage"]
UNEMPLOYMENT = ["Unemployment rate", "unemployment", "jobless rate", "people out of work"]
FAT_PEOPLE_OK = [*OBESITY, "fat people", "percent fat"]
DENSITY = ["Population density", "density", "people per square mile", "people per square kilometer"]
GDP = ["GDP per capita", "gdp per person", "income per capita", "average income"]


@pytest.mark.parametrize(
    "guess, accepted",
    [
        ("obesity", OBESITY),
        ("fat people", FAT_PEOPLE_OK),                 # the listed two-word phrasing still counts
        ("people per sq mile", DENSITY),
        ("density", DENSITY),                          # one word, listed on its own
        ("Obesity rate by state", OBESITY),
        ("obesty rate", OBESITY),                      # typo
        ("the % of adults who are obese", OBESITY),    # filler and symbols
        ("rate of obesity in the US", OBESITY),        # word order, geography
        ("people with no health insurance", UNINSURED),
        ("percent uninsured", UNINSURED),
        ("unemployement rate", UNEMPLOYMENT),
        ("joblss rate", UNEMPLOYMENT),
        ("averge unemployment rate", UNEMPLOYMENT),    # typo in a filler word
        ("GDP per capta", GDP),
        ("gross domestic product per person", GDP),
    ],
)
def test_accepts(guess, accepted):
    assert judge(guess, accepted).correct


@pytest.mark.parametrize(
    "guess, accepted",
    [
        ("overweight", OBESITY),
        ("fat", FAT_PEOPLE_OK),                         # "fat people" is listed; the bare word is not
        ("square miles", DENSITY),                     # filler dropped from "people per square mile"
        ("work", UNEMPLOYMENT),                        # ... and from "people out of work"
        ("diabetes rate", OBESITY),
        ("bmi", OBESITY),                              # one word of a longer phrasing
        ("health insurance", UNINSURED),               # the opposite
        ("people with health insurance", UNINSURED),
        ("employment rate", UNEMPLOYMENT),             # one letter pair away, opposite meaning
        ("jobs", UNEMPLOYMENT),
        ("gdp", GDP),                                  # the total, not per person
        ("total gdp", GDP),
        ("", OBESITY),
        ("???", OBESITY),
    ],
)
def test_rejects(guess, accepted):
    assert not judge(guess, accepted).correct


def test_closeness_is_consistent_with_the_verdict():
    right = judge("obesity", OBESITY, threshold=0.85)
    wrong = judge("overweight", OBESITY, related=["overweight"], threshold=0.85)
    cold = judge("volcanoes", OBESITY, related=["overweight"], threshold=0.85)
    assert right.closeness >= 0.85
    assert cold.closeness < wrong.closeness < 0.85


def test_related_terms_only_warm_a_guess_never_win_it():
    verdict = judge("overweight adults", OBESITY, related=["overweight", "overweight adults"])
    assert not verdict.correct and verdict.closeness >= 0.5


def test_normalisation():
    assert canonical("Obesity rates, by State") == canonical("obesity")
    assert canonical("births per 1,000 people") == canonical("births per 1000")
    assert [t.stem for t in tokenize("population")] == ["population"]  # weak words survive alone
    assert "NEG" in [t.stem for t in tokenize("without insurance")]
