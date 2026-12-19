import pymupdf
from app.models import Trip


def generate_itinerary_pdf(trip: Trip) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    y = 50

    def write_line(text: str, size: int = 11, bold: bool = False):
        nonlocal page, y
        if y > 780:
            page = doc.new_page()
            y = 50
        font = "helv"
        page.insert_text((45, y), text[:105], fontsize=size, fontname=font)
        y += size + 6

    write_line(f"TravelMind AI Itinerary: {trip.title}", size=16)
    write_line(f"Dates: {trip.start_date} to {trip.end_date} | Status: {trip.status.upper()}", size=10)
    write_line(f"Budget: {trip.currency} {trip.budget:.2f} | Data Source: {trip.data_source}", size=10)
    y += 6
    write_line("Summary:", size=12)
    for chunk in [trip.summary[i : i + 95] for i in range(0, len(trip.summary), 95)]:
        write_line(chunk, size=10)

    y += 8
    write_line("Day-by-Day Schedule:", size=12)
    for item in trip.itinerary_items:
        verified_tag = "Verified Pin" if item.is_verified_location else "Unverified"
        write_line(
            f"Day {item.day_number} [{item.time_slot}] {item.title} - {item.location_name} ({verified_tag}) [{trip.currency} {item.estimated_cost:.2f}]",
            size=10,
        )
        if item.notes:
            write_line(f"   Notes: {item.notes}", size=9)

    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes
