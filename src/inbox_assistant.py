"""Rule-based, privacy-conscious drafts for the supplied support inbox."""

from __future__ import annotations

import argparse
import json
import re
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

TICKET_PATTERN = re.compile(r"\bSR[- ]?\d{4,5}\b", re.IGNORECASE)
SENSITIVE_PATTERNS = (
    re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"),  # Aadhaar-like 12 digits
    re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9](?:[\s-]?\d){9}(?!\d)"),
)


def redact(text: str) -> str:
    """Remove Aadhaar-like numbers and Indian phone numbers from output text."""
    for pattern in SENSITIVE_PATTERNS:
        text = pattern.sub("[redacted]", text)
    return text


def extract_ticket(text: str) -> str | None:
    match = TICKET_PATTERN.search(text)
    if not match:
        return None
    digits = re.search(r"\d{4,5}", match.group(0))
    return f"SR-{digits.group(0)}" if digits else None


def classify(email: dict[str, Any]) -> tuple[str, str, str, bool]:
    text = f"{email.get('subject', '')} {email.get('body', '')}".lower()
    if any(word in text for word in ("burning", "smell", "smoke", "spark", "safe to use")):
        return "safety_concern", "high", "Possible appliance safety issue", True
    if any(word in text for word in ("rude", "behaviour", "behavior", "extra in cash", "consumer forum", "third visit", "third mail", "very disappointed")):
        return "service_complaint", "high", "Complaint or repeated service failure", True
    if "aadhaar" in text or "warranty claim" in text:
        return "warranty_documents", "high", "Warranty documents / personal data", True
    if "refund" in text or "returned" in text or "money back" in text:
        return "refund", "medium", "Refund status", True
    if "cancel" in text:
        return "cancellation", "medium", "Service cancellation request", True
    if "install" in text or "book" in text and "geyser" in text:
        return "installation", "medium", "New installation request", True
    if "partnership" in text or "platform" in text and "brands" in text:
        return "partnership", "low", "Business partnership enquiry", True
    if extract_ticket(text):
        return "service_status", "medium", "Service request status", False
    if "invoice" in text or "payment reminder" in text:
        return "billing", "medium", "Supplier payment reminder", True
    return "other", "medium", "Needs inbox triage", True


def ticket_sentence(ticket: dict[str, Any], export_date: date) -> str:
    status = ticket.get("status", "unknown")
    visit = ticket.get("visit_date")
    slot = ticket.get("slot")
    if status == "scheduled" and visit and slot:
        return f"The export lists this request as scheduled for {visit}, {slot} (exported {export_date.isoformat()})."
    if status == "awaiting_part":
        return "The export lists this request as awaiting a part; it does not provide a visit date."
    if status == "awaiting_documents":
        return "The export lists this request as awaiting documents; it does not provide a visit date."
    if status == "unassigned":
        return "The export lists this request as unassigned and has no visit date."
    if status == "closed":
        return "The export lists this request as closed."
    return f"The export lists this request status as {status}; no visit details are provided."


def draft_reply(category: str, ticket: dict[str, Any] | None, email: dict[str, Any], export_date: date) -> tuple[str, bool, str]:
    ticket_id = ticket.get("ticket") if ticket else extract_ticket(f"{email.get('subject', '')} {email.get('body', '')}")
    needs_review = False
    if category == "service_status":
        if ticket:
            draft = f"Hello, {ticket_sentence(ticket, export_date)} Please have our team verify the latest status, as this export may not reflect current updates."
        else:
            draft = f"Hello, we could not find {ticket_id or 'the referenced request'} in the supplied ticket export. Our support team will need to check the latest record and confirm your service status."
            needs_review = True
        status = ticket.get("status", "not_found") if ticket else "not_found"
    elif category == "safety_concern":
        draft = "Hello, please keep the appliance unplugged and do not use it. We cannot determine its safety remotely. Please contact our support team promptly for guidance and inspection arrangements. If there is active smoke or fire, move away and contact local emergency services."
        needs_review, status = True, ticket.get("status", "matched") if ticket else "not_matched"
    elif category == "service_complaint":
        detail = f" {ticket_sentence(ticket, export_date)}" if ticket else ""
        draft = f"Hello, we are sorry to hear about this experience. We have noted your concern and request a review by our service team.{detail} They will need to investigate and follow up; we cannot confirm an outcome from this inbox data."
        needs_review, status = True, ticket.get("status", "not_matched") if ticket else "not_matched"
    elif category == "refund":
        draft = "Hello, we understand you are checking on your refund. The supplied service-ticket export does not include order or refund records, so our team needs to verify the return and payment status before confirming a date."
        needs_review, status = True, "not_in_ticket_export"
    elif category == "cancellation":
        draft = "Hello, we have received your cancellation request. Our service team needs to confirm and process the cancellation; this message does not confirm that the request has been cancelled."
        needs_review, status = True, ticket.get("status", "not_matched") if ticket else "not_matched"
    elif category == "warranty_documents":
        draft = "Hello, we received your message. For your privacy, please do not send identity numbers by email. Our team should verify the warranty documents through an approved secure channel and confirm what is required."
        needs_review, status = True, ticket.get("status", "not_matched") if ticket else "not_matched"
    elif category == "installation":
        draft = "Hello, thank you for contacting us about installation. Our team can confirm the booking process and availability for your product; no booking has been made based on this email."
        needs_review, status = True, "not_applicable"
    elif category == "partnership":
        draft = "Hello, thank you for reaching out. We have shared your enquiry with the appropriate team for review."
        needs_review, status = True, "not_applicable"
    elif category == "billing":
        draft = "Hello, thank you for the reminder. Our accounts team will need to verify the invoice and payment status before confirming next steps."
        needs_review, status = True, "not_applicable"
    else:
        draft = "Hello, thank you for contacting us. Our support team will review your message and follow up with the appropriate information."
        needs_review, status = True, "not_matched"
    return redact(draft), needs_review, status


def appointment_has_ended(ticket: dict[str, Any] | None, email: dict[str, Any]) -> bool:
    """Return true only when a parseable appointment end precedes the email time."""
    if not ticket or not ticket.get("visit_date") or not ticket.get("slot"):
        return False
    match = re.fullmatch(r"\s*(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})\s*", str(ticket["slot"]))
    received_text = email.get("received")
    if not match or not received_text:
        return False
    try:
        received = datetime.fromisoformat(str(received_text))
        visit_day = date.fromisoformat(str(ticket["visit_date"]))
        end_time = time.fromisoformat(match.group(2))
        appointment_end = datetime.combine(visit_day, end_time, tzinfo=received.tzinfo)
    except (TypeError, ValueError):
        return False
    if received.tzinfo is None:
        return False
    return received >= appointment_end


def appointment_window_is_open(ticket: dict[str, Any] | None, email: dict[str, Any]) -> bool:
    """Return true when a parseable scheduled slot contains the email timestamp."""
    if not ticket or not ticket.get("visit_date") or not ticket.get("slot"):
        return False
    match = re.fullmatch(r"\s*(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})\s*", str(ticket["slot"]))
    received_text = email.get("received")
    if not match or not received_text:
        return False
    try:
        received = datetime.fromisoformat(str(received_text))
        if received.tzinfo is None:
            return False
        visit_day = date.fromisoformat(str(ticket["visit_date"]))
        start = datetime.combine(visit_day, time.fromisoformat(match.group(1)), tzinfo=received.tzinfo)
        end = datetime.combine(visit_day, time.fromisoformat(match.group(2)), tzinfo=received.tzinfo)
    except (TypeError, ValueError):
        return False
    return start <= received < end


def process_data(data: dict[str, Any]) -> list[dict[str, Any]]:
    inbox = data.get("inbox")
    tickets = data.get("open_tickets_export", {}).get("tickets")
    if not isinstance(inbox, list) or not isinstance(tickets, list):
        raise ValueError("Input must contain inbox and open_tickets_export.tickets lists")
    by_id = {str(t.get("ticket", "")).upper(): t for t in tickets if t.get("ticket")}
    results = []
    exported_at = data.get("open_tickets_export", {}).get("exported_at", "2026-12-11T00:00:00+00:00")
    export_date = datetime.fromisoformat(exported_at).date()
    for email in inbox:
        if not isinstance(email, dict):
            raise ValueError("Each inbox item must be an object")
        text = f"{email.get('subject', '')} {email.get('body', '')}"
        ticket_id = extract_ticket(text)
        ticket = by_id.get(ticket_id) if ticket_id else None
        category, priority, reason, review = classify(email)
        reply, draft_review, ticket_status = draft_reply(category, ticket, email, export_date)
        if category == "service_status" and ticket and ticket.get("status") in {"unassigned", "awaiting_part"} and not ticket.get("visit_date"):
            review = True
            reason = "No appointment date is available; human confirmation needed"
        stale = appointment_has_ended(ticket, email)
        if category == "service_status" and ticket and stale:
            review = True
            reply += " The listed visit slot has ended, so please have the team verify the outcome."
        results.append({
            "email_id": str(email.get("id", "")),
            "received": email.get("received"),
            "subject": redact(str(email.get("subject", ""))),
            "customer_email": redact(str(email.get("body", ""))),
            "category": category,
            "priority": priority,
            "review_reason": reason if review or draft_review else "",
            "needs_human_review": bool(review or draft_review),
            "ticket_id": ticket_id,
            "ticket_match": bool(ticket),
            "ticket_status": ticket_status,
            "suggested_reply": reply,
        })
    # Ticket ID plus normalized subject is a conservative thread proxy when no provider thread ID exists.
    originals = {str(email.get("id", "")): email for email in inbox}
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for item in results:
        original = originals[item["email_id"]]
        subject = re.sub(r"^(?:(?:re|fw|fwd)\s*:\s*)+", "", str(original.get("subject", "")).strip(), flags=re.I)
        if item["ticket_id"] and subject:
            groups.setdefault((item["ticket_id"], subject.casefold()), []).append(item)
    for (ticket_id, _), messages in groups.items():
        if len(messages) < 2:
            continue
        messages.sort(key=lambda item: (item.get("received") or "", item["email_id"]))
        thread_ids = [item["email_id"] for item in messages]
        for item in messages:
            item["thread_id"] = ticket_id
            item["thread_email_ids"] = thread_ids
        latest = messages[-1]
        latest["needs_human_review"] = True
        latest["review_reason"] = "Latest message in a repeated ticket conversation; review the full thread before replying"
        latest_context = re.sub(r"\s+", " ", str(originals[latest["email_id"]].get("body", ""))).strip()
        latest_context = redact(latest_context)
        latest_ticket = by_id.get(ticket_id)
        latest_email = originals[latest["email_id"]]
        if appointment_window_is_open(latest_ticket, latest_email):
            followup = "Our service team needs to confirm whether the technician is still expected within the scheduled window and provide an update."
        elif appointment_has_ended(latest_ticket, latest_email):
            followup = "Our service team needs to verify whether the visit took place and provide an update."
        else:
            followup = "Our service team needs to confirm the appointment status and provide an update."
        latest["suggested_reply"] = redact(
            f"Hello, we are sorry for the inconvenience. We understand you have followed up several times and shared: “{latest_context}” "
            f"{followup} We cannot confirm a new appointment or resolution from the supplied export."
        )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("data/client-inbox.json"))
    parser.add_argument("--output", type=Path, default=Path("output/review-results.md"))
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8-sig"))
    results = process_data(data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Support inbox draft review", "", f"Processed {len(results)} emails. Human review required for {sum(r['needs_human_review'] for r in results)}.", ""]
    for item in results:
        lines.extend([
            f"## {item['email_id']} — {item['subject']}",
            f"- **Received:** {item['received']}",
            f"- **Customer email:** {item['customer_email']}",
            f"- **Category / priority:** {item['category']} / {item['priority']}",
            f"- **Ticket:** {item['ticket_id'] or 'none'} ({item['ticket_status']}; match: {'yes' if item['ticket_match'] else 'no'})",
            f"- **Conversation:** {item.get('thread_id', 'single message')} (emails: {', '.join(item.get('thread_email_ids', [item['email_id']]))})",
            f"- **Human review:** {'Yes — ' + item['review_reason'] if item['needs_human_review'] else 'No'}",
            f"- **Suggested reply:** {item['suggested_reply']}", "",
        ])
    args.output.write_text("\n".join(lines), encoding="utf-8")
    print(f"Processed {len(results)} emails; {sum(r['needs_human_review'] for r in results)} flagged for human review.")
    print(f"Review file: {args.output}")


if __name__ == "__main__":
    main()
