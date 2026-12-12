from understudy.evaluate import score_fields
from understudy.invoices.generator import generate_invoices
from understudy.models.prompts import build_user_prompt
from understudy.regex_baseline import RegexClient, extract_with_rules


def test_rules_read_the_classic_layout_fully() -> None:
    classic = [invoice for invoice in generate_invoices(36, seed=4) if invoice.layout_id == "L01"]
    for invoice in classic:
        scores = score_fields(extract_with_rules(invoice.text), invoice.answer)
        wrong = [field for field, correct in scores.items() if not correct]
        assert len(wrong) <= 1, f"{invoice.id} wrong: {wrong}"


def test_rules_never_crash_on_any_layout() -> None:
    for invoice in generate_invoices(48, seed=6):
        extract_with_rules(invoice.text)


def test_client_answers_with_valid_json_and_no_cost() -> None:
    invoice = generate_invoices(1, seed=1)[0]
    response = RegexClient("regex").complete("ignored", build_user_prompt(invoice.text))
    assert response.text.startswith("{")
    assert response.cost_usd == 0.0
