import pymupdf as fitz  # PyMuPDF
from app.services.budget import calculate_budget_summary
from app.services.pdf_extractor import extract_confirmation_from_pdf


def test_budget_calculation_and_group_split():
    members = [
        {"name": "Alice", "share_weight": 1.0},
        {"name": "Bob", "share_weight": 1.0},
    ]
    expenses = [
        {"amount": 100.0, "paid_by": "Alice", "split_among": '["Alice", "Bob"]'},
        {"amount": 40.0, "paid_by": "Bob", "split_among": '["Alice", "Bob"]'},
    ]
    summary = calculate_budget_summary(
        total_budget=500.0,
        itinerary_costs=[80.0, 120.0],
        expenses=expenses,
        members=members,
    )
    assert summary["planned_itinerary_cost"] == 200.0
    assert summary["actual_spent"] == 140.0
    assert summary["remaining_budget"] == 360.0
    assert summary["utilization_percent"] == 28.0
    assert summary["group_balances"]["Alice"] == 30.0
    assert summary["group_balances"]["Bob"] == -30.0


def test_budget_overrun_recommendation():
    summary = calculate_budget_summary(
        total_budget=100.0,
        itinerary_costs=[150.0],
        expenses=[{"amount": 120.0, "paid_by": "You", "split_among": "[]"}],
        members=[],
    )
    assert summary["remaining_budget"] == -20.0
    assert any("exceed budget" in r.lower() for r in summary["recommendations"])
    assert any("over budget" in r.lower() for r in summary["recommendations"])


def test_pymupdf_ticket_extraction():
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "AIRLINE E-TICKET\n"
        "Confirmation: ABC987\n"
        "Passenger: Jane Doe\n"
        "Date: 2026-08-15\n"
        "Total: USD 349.50\n",
    )
    pdf_bytes = doc.tobytes()
    doc.close()

    parsed = extract_confirmation_from_pdf(pdf_bytes, "flight_ticket.pdf")
    assert parsed["doc_type"] == "flight_ticket"
    assert parsed["confirmation_code"] == "ABC987"
    assert parsed["passenger_or_guest"] == "Jane Doe"
    assert parsed["travel_date"] == "2026-08-15"
    assert "349.50" in parsed["total_amount"]
