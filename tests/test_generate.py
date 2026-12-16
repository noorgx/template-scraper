from conftest import ScriptedLLM, page, ref

from template_scraper import generate as gen
from template_scraper.schemas import SCHEMAS


def samples(site="bookshelf", layout="v1"):
    return [page(site, layout, 1), page(site, layout, 2)]


def test_accepts_a_passing_template_on_the_first_attempt():
    llm = ScriptedLLM(ref("bookshelf-v1"))
    res = gen.generate(llm, SCHEMAS["books"], samples())
    assert res.ok and len(res.attempts) == 1


def test_feeds_problems_and_raw_values_back_then_accepts_the_fix():
    bad = ref("bookshelf-v1").model_copy(deep=True)
    bad.fields[3].selector = ".stars"  # no such element
    llm = ScriptedLLM(bad, ref("bookshelf-v1"))
    res = gen.generate(llm, SCHEMAS["books"], samples())
    assert res.ok and len(res.attempts) == 2
    assert "matched NO element inside the item" in llm.prompts[1]


def test_types_come_from_the_schema_not_the_model():
    t = ref("bookshelf-v1").model_copy(deep=True)
    t.fields[2].type = "string"
    res = gen.generate(ScriptedLLM(t), SCHEMAS["books"], samples())
    assert res.template.fields[2].type == "number"


def test_merges_the_best_rule_per_field_when_every_attempt_fails():
    a = ref("hireboard-v1").model_copy(deep=True)
    a.fields[3].regex = r"(\d+)"  # salary_min cut at the comma
    b = ref("hireboard-v1").model_copy(deep=True)
    b.fields[4].selector = ".nope"  # salary_max missing
    res = gen.generate(ScriptedLLM(a, b, a, b), SCHEMAS["jobs"], samples("hireboard"))
    assert res.ok
    assert res.template.fields[3].regex == ref("hireboard-v1").fields[3].regex


def test_repair_prompt_carries_the_old_template_and_the_problems():
    llm = ScriptedLLM(ref("bookshelf-v2"))
    res = gen.repair(
        llm,
        SCHEMAS["books"],
        ref("bookshelf-v1"),
        samples("bookshelf", "v2"),
        ["item_selector matched nothing on 2 of 2 pages"],
    )
    assert res.ok
    assert "article.product_pod" in llm.prompts[0] and "matched nothing" in llm.prompts[0]


def test_a_failed_model_call_is_one_attempt_not_the_end():
    from template_scraper.llm import LLMError

    class Flaky(ScriptedLLM):
        def structured(self, step, system, user, schema):
            if not self.prompts:
                self.prompts.append(user)
                raise LLMError("timed out")
            return super().structured(step, system, user, schema)

    res = gen.generate(Flaky(ref("bookshelf-v1")), SCHEMAS["books"], samples())
    assert res.ok and res.errors == ["timed out"]


def test_an_invalid_selector_is_a_problem_for_the_model_not_a_crash():
    bad = ref("bookshelf-v1").model_copy(deep=True)
    bad.fields[0].selector = "h3 >> a"
    llm = ScriptedLLM(bad, ref("bookshelf-v1"))
    res = gen.generate(llm, SCHEMAS["books"], samples())
    assert res.ok and len(res.attempts) == 2
    assert "is not valid CSS" in llm.prompts[1]
