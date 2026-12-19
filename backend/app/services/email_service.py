from email.message import EmailMessage
import smtplib
from app.config import get_settings


def send_invitation_email(
    to_email: str,
    trip_title: str,
    inviter_name: str,
    invite_link: str,
) -> tuple[bool, str]:
    """Send invitation via configurable SMTP. Never reports sent unless SMTP succeeds."""
    settings = get_settings()
    if not settings.is_smtp_configured:
        return (
            False,
            "SMTP not configured (set SMTP_HOST and SMTP_FROM_EMAIL in .env). Share the secure invitation link manually.",
        )

    msg = EmailMessage()
    msg["Subject"] = f"You're invited to join '{trip_title}' on TravelMind AI"
    msg["From"] = settings.smtp_from_email
    msg["To"] = to_email
    msg.set_content(
        f"Hi,\n\n{inviter_name} invited you to collaborate on the trip '{trip_title}' in TravelMind AI.\n\n"
        f"Accept or decline the invitation using this secure link:\n{invite_link}\n\n"
        "This link expires automatically.\n"
    )

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            if settings.smtp_use_tls:
                server.starttls()
            if settings.smtp_username and settings.smtp_password:
                server.login(settings.smtp_username, settings.smtp_password)
            refused = server.send_message(msg)
            if refused:
                return False, f"SMTP refused recipient: {list(refused.keys())}"
        return True, "Email confirmed submitted via SMTP"
    except Exception as exc:
        return False, f"SMTP delivery failed: {exc}"
