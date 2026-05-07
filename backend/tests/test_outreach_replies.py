"""Tests for reply detection and classification: bounces, auto-reply/left, human reply, contact extraction."""

import pytest

from app.modules.outreach.reply_service import (
    ClassificationResult,
    ReplyClassifier,
    extract_all_contacts,
    extract_bounce_reason,
    extract_bounced_recipient,
    strip_quoted_text,
)


# --------------------------------------------------------------------------
# Reply classifier: bounce detection
# --------------------------------------------------------------------------

class TestClassifyBounce:
    def test_bounce_from_mailer_daemon(self):
        result = ReplyClassifier.classify(
            from_email="MAILER-DAEMON@google.com",
            subject="Delivery Status Notification (Failure)",
            body_text="Your message wasn't delivered to recipient@example.com. "
            "550 5.1.1 The email account does not exist.",
            recipient_email="sender@rmc.in",
        )
        assert result.classification == "bounce"

    def test_bounce_from_postmaster(self):
        result = ReplyClassifier.classify(
            from_email="postmaster@outlook.com",
            subject="Undeliverable: Your inquiry",
            body_text="Delivery has failed to these recipients.\nrecipient@co.com",
            recipient_email="sender@rmc.in",
        )
        assert result.classification == "bounce"

    def test_bounce_body_smtp_code(self):
        result = ReplyClassifier.classify(
            from_email="noreply@server.com",
            subject="Re: Your message",
            body_text="550 5.1.1 user unknown. Mailbox not found.",
            recipient_email="sender@rmc.in",
        )
        assert result.classification == "bounce"

    def test_bounce_undeliverable_subject(self):
        result = ReplyClassifier.classify(
            from_email="system@company.com",
            subject="Mail delivery failed: returning message to sender",
            body_text="The following message could not be delivered.",
            recipient_email="sender@rmc.in",
        )
        assert result.classification == "bounce"


# --------------------------------------------------------------------------
# Reply classifier: auto-reply / left company
# --------------------------------------------------------------------------

class TestClassifyAutoReplyLeft:
    def test_left_company_pattern(self):
        result = ReplyClassifier.classify(
            from_email="autoreply@bigcorp.com",
            subject="Out of Office",
            body_text="John Smith is no longer with BigCorp. "
            "Please contact Jane Doe <jane.doe@bigcorp.com> for any inquiries.",
            recipient_email="sender@rmc.in",
        )
        assert result.classification == "auto_reply_left"
        assert result.extracted_email == "jane.doe@bigcorp.com"
        assert result.extracted_name == "Jane Doe"

    def test_has_departed_pattern(self):
        result = ReplyClassifier.classify(
            from_email="hr@company.com",
            subject="Re: Introduction",
            body_text="Mike Johnson has departed the company. "
            "You may reach out to Sarah Lee at sarah@company.com for assistance.",
            recipient_email="sender@rmc.in",
        )
        assert result.classification == "auto_reply_left"
        assert result.extracted_email == "sarah@company.com"

    def test_redirect_with_contact(self):
        result = ReplyClassifier.classify(
            from_email="old.employee@corp.com",
            subject="Re: Partnership",
            body_text="I have left the company. Please contact new.person@corp.com "
            "for further discussion.",
            recipient_email="sender@rmc.in",
        )
        assert result.classification == "auto_reply_left"
        assert result.extracted_email == "new.person@corp.com"


# --------------------------------------------------------------------------
# Reply classifier: human reply
# --------------------------------------------------------------------------

class TestClassifyHumanReply:
    def test_normal_reply(self):
        result = ReplyClassifier.classify(
            from_email="john@customer.com",
            subject="Re: Product inquiry",
            body_text="Thanks for reaching out! We are interested in your polyamine product. "
            "Can you send us a sample?",
            recipient_email="sender@rmc.in",
        )
        assert result.classification == "human_reply"

    def test_short_reply(self):
        result = ReplyClassifier.classify(
            from_email="buyer@co.com",
            subject="Re: Introduction",
            body_text="Yes, let's schedule a call.",
            recipient_email="sender@rmc.in",
        )
        assert result.classification == "human_reply"

    def test_empty_body_is_human(self):
        result = ReplyClassifier.classify(
            from_email="person@co.com",
            subject="Re: Follow up",
            body_text="",
            recipient_email="sender@rmc.in",
        )
        assert result.classification == "human_reply"


# --------------------------------------------------------------------------
# Contact extraction
# --------------------------------------------------------------------------

class TestExtractContacts:
    def test_extract_named_contact(self):
        body = "Please contact Jane Doe <jane.doe@bigcorp.com> for any inquiries."
        contacts = extract_all_contacts(body, from_email="auto@bigcorp.com")
        assert len(contacts) >= 1
        assert contacts[0]["email"] == "jane.doe@bigcorp.com"
        assert contacts[0]["name"] == "Jane Doe"

    def test_extract_reach_out_pattern(self):
        body = "You can reach out to Bob Smith at bob@supplier.com for details."
        contacts = extract_all_contacts(body)
        assert len(contacts) >= 1
        found_emails = [c["email"] for c in contacts]
        assert "bob@supplier.com" in found_emails

    def test_excludes_sender_and_recipient(self):
        body = "Contact info@co.com or support@co.com"
        contacts = extract_all_contacts(
            body, from_email="info@co.com", recipient_email="support@co.com"
        )
        assert len(contacts) == 0

    def test_excludes_system_emails(self):
        body = "Contact noreply@server.com for info."
        contacts = extract_all_contacts(body)
        assert len(contacts) == 0


# --------------------------------------------------------------------------
# Helper functions
# --------------------------------------------------------------------------

class TestStripQuotedText:
    def test_strips_original_message(self):
        body = "Thanks for the info.\n\n--- Original Message ---\nOld text here."
        result = strip_quoted_text(body)
        assert "Thanks for the info" in result
        assert "Old text here" not in result

    def test_strips_on_wrote(self):
        body = "Got it, thanks!\n\nOn Mon, Jan 1 2026, sender@rmc.in wrote:\n> original text"
        result = strip_quoted_text(body)
        assert "Got it" in result

    def test_empty_body(self):
        assert strip_quoted_text("") == ""
        assert strip_quoted_text(None) == ""


class TestExtractBounceReason:
    def test_extract_smtp_error(self):
        body = "550 5.1.1 The email account that you tried to reach does not exist."
        reason = extract_bounce_reason(body)
        assert reason is not None
        assert "550" in reason

    def test_no_reason_in_body(self):
        reason = extract_bounce_reason("Hello, this is a normal reply.")
        assert reason is None


class TestExtractBouncedRecipient:
    def test_extract_from_body(self):
        body = "Your message wasn't delivered to john@example.com because the address wasn't found."
        recipient = extract_bounced_recipient(body)
        assert recipient == "john@example.com"

    def test_extract_from_headers(self):
        headers = {"x-failed-recipients": "failed@example.com"}
        recipient = extract_bounced_recipient("", headers=headers)
        assert recipient == "failed@example.com"
