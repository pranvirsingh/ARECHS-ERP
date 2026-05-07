"""Multi-step sequence execution engine.
Ported from MPS Commercial followup_scheduler.py, generalized for sequences.

Flow:
1. Enroll contacts in a sequence -> creates OutSequenceEnrollment
2. Background task checks enrollments where next_step_at <= now()
3. For each due enrollment:
   a. Look up current step from OutSequenceStep
   b. If email step: send email via GmailService, create OutSendLog, advance
   c. If wait step: set next_step_at = now + delay
   d. If condition step: evaluate condition, branch accordingly
4. If contact replies -> enrollment status = "replied" (stop)
5. If bounce -> enrollment status = "bounced" (stop)
"""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.outreach.models import (
    OutSequence,
    OutSequenceStep,
    OutSequenceEnrollment,
    OutSendLog,
    OutEmailAccount,
)
from app.modules.outreach.gmail_service import (
    GmailService,
    EmailTemplateEngine,
    RateLimitExceeded,
)

logger = logging.getLogger(__name__)


class SequenceService:
    """Manages sequence enrollment and step execution."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def enroll_contacts(
        self,
        sequence_id: uuid.UUID,
        contact_ids: list[uuid.UUID],
    ) -> list[OutSequenceEnrollment]:
        """Enroll contacts in a sequence. Skips already-enrolled contacts."""
        sequence_result = await self.db.execute(
            select(OutSequence).where(
                OutSequence.id == sequence_id, OutSequence.status == "active"
            )
        )
        sequence = sequence_result.scalar_one_or_none()
        if not sequence:
            raise ValueError(f"Sequence {sequence_id} not found or not active")

        # Get first step to validate sequence has steps
        first_step = await self.db.execute(
            select(OutSequenceStep)
            .where(OutSequenceStep.sequence_id == sequence_id)
            .order_by(OutSequenceStep.step_order)
            .limit(1)
        )
        step = first_step.scalar_one_or_none()
        if not step:
            raise ValueError("Sequence has no steps")

        enrollments: list[OutSequenceEnrollment] = []
        for contact_id in contact_ids:
            # Check for existing enrollment
            existing = await self.db.execute(
                select(OutSequenceEnrollment).where(
                    OutSequenceEnrollment.sequence_id == sequence_id,
                    OutSequenceEnrollment.contact_id == contact_id,
                )
            )
            if existing.scalar_one_or_none():
                continue

            enrollment = OutSequenceEnrollment(
                sequence_id=sequence_id,
                contact_id=contact_id,
                current_step=1,
                status="active",
                next_step_at=datetime.now(timezone.utc),  # Execute first step immediately
            )
            self.db.add(enrollment)
            enrollments.append(enrollment)

        sequence.total_enrolled = (sequence.total_enrolled or 0) + len(enrollments)
        await self.db.commit()
        return enrollments

    async def execute_due_enrollments(self) -> int:
        """Process all enrollments where next_step_at <= now and status = active.
        Called by the background sequence_executor task.
        Returns count of steps executed.
        """
        now = datetime.now(timezone.utc)
        result = await self.db.execute(
            select(OutSequenceEnrollment).where(
                OutSequenceEnrollment.status == "active",
                OutSequenceEnrollment.next_step_at <= now,
            )
        )
        due_enrollments = list(result.scalars().all())

        if not due_enrollments:
            return 0

        logger.info("Processing %d due sequence enrollments", len(due_enrollments))
        executed = 0

        for enrollment in due_enrollments:
            try:
                advanced = await self._execute_current_step(enrollment)
                if advanced:
                    executed += 1
            except RateLimitExceeded as e:
                logger.warning("Rate limit hit during sequence execution: %s", e)
                break  # Stop processing further enrollments for this cycle
            except Exception as e:
                logger.error(
                    "Error executing step %d for enrollment %s: %s",
                    enrollment.current_step,
                    enrollment.id,
                    e,
                )

        return executed

    async def _execute_current_step(
        self, enrollment: OutSequenceEnrollment
    ) -> bool:
        """Execute the current step for an enrollment. Returns True if advanced."""
        # Look up the step definition
        step_result = await self.db.execute(
            select(OutSequenceStep).where(
                OutSequenceStep.sequence_id == enrollment.sequence_id,
                OutSequenceStep.step_order == enrollment.current_step,
            )
        )
        step = step_result.scalar_one_or_none()
        if not step:
            # No more steps: mark completed
            enrollment.status = "completed"
            enrollment.completed_at = datetime.now(timezone.utc)
            seq = await self._get_sequence(enrollment.sequence_id)
            if seq:
                seq.total_completed = (seq.total_completed or 0) + 1
            await self.db.commit()
            return True

        # --- EMAIL STEP ---
        if step.step_type == "email":
            return await self._execute_email_step(enrollment, step)

        # --- WAIT STEP ---
        if step.step_type == "wait":
            delay_hours = (step.delay_days or 0) * 24 + (step.delay_hours or 0)
            enrollment.next_step_at = datetime.now(timezone.utc) + timedelta(hours=delay_hours)
            enrollment.current_step += 1
            await self.db.commit()
            return True

        # --- CONDITION STEP ---
        if step.step_type == "condition":
            return await self._execute_condition_step(enrollment, step)

        return False

    async def _execute_email_step(
        self, enrollment: OutSequenceEnrollment, step: OutSequenceStep
    ) -> bool:
        """Send email for a sequence step. Ported from MPS followup_scheduler._process_rule."""
        # Get the sequence to find sender account
        seq = await self._get_sequence(enrollment.sequence_id)
        if not seq or not seq.sender_email_id:
            logger.warning(
                "Sequence %s has no sender account", enrollment.sequence_id
            )
            return False

        # Check if contact already replied or bounced (guard against race)
        existing_reply = await self.db.execute(
            select(OutSendLog).where(
                OutSendLog.sequence_id == enrollment.sequence_id,
                OutSendLog.contact_id == enrollment.contact_id,
                OutSendLog.replied_at.isnot(None),
            )
        )
        if existing_reply.scalar_one_or_none():
            enrollment.status = "replied"
            seq.total_replied = (seq.total_replied or 0) + 1
            await self.db.commit()
            return True

        # Get sender account and build GmailService
        acct_result = await self.db.execute(
            select(OutEmailAccount).where(OutEmailAccount.id == seq.sender_email_id)
        )
        account = acct_result.scalar_one_or_none()
        if not account:
            return False

        gmail = GmailService(self.db, account)
        template_engine = EmailTemplateEngine()

        # Resolve contact for template variables
        contact = await self._get_contact(enrollment.contact_id)
        if not contact or not getattr(contact, "email", None):
            enrollment.status = "bounced"
            await self.db.commit()
            return True

        variables = {
            "first_name": getattr(contact, "first_name", "") or "",
            "last_name": getattr(contact, "last_name", "") or "",
            "company_name": getattr(contact, "company", "") or "",
            "your_name": account.display_name or account.email.split("@")[0],
        }

        subject = template_engine.substitute_variables(
            step.subject_template or "", variables
        )
        body = template_engine.substitute_variables(
            step.body_template or "", variables
        )

        # Convert plain text to HTML if needed
        html_body = body
        if not body.strip().startswith("<"):
            html_body = (
                f"<html><body><p>{body.replace(chr(10), '<br>')}</p></body></html>"
            )

        # Send
        result = await gmail.send_email(
            to_email=contact.email,
            subject=subject,
            body=html_body,
            from_email=account.email,
            is_html=True,
        )

        if result["success"]:
            contact_full_name = (
                f"{getattr(contact, 'first_name', '')} {getattr(contact, 'last_name', '')}".strip()
            )
            send_log = OutSendLog(
                sequence_id=enrollment.sequence_id,
                contact_id=enrollment.contact_id,
                recipient_email=contact.email,
                recipient_name=contact_full_name or None,
                subject=subject,
                body=body,
                status="sent",
                sent_at=datetime.now(timezone.utc),
                message_id=result.get("message_id"),
                thread_id=result.get("thread_id"),
                followup_step=enrollment.current_step,
            )
            self.db.add(send_log)

            # Advance to next step
            enrollment.current_step += 1
            # Next step timing: check if next step is a wait, otherwise execute soon
            next_step = await self.db.execute(
                select(OutSequenceStep).where(
                    OutSequenceStep.sequence_id == enrollment.sequence_id,
                    OutSequenceStep.step_order == enrollment.current_step,
                )
            )
            ns = next_step.scalar_one_or_none()
            if ns and ns.step_type == "wait":
                delay = (ns.delay_days or 0) * 24 + (ns.delay_hours or 0)
                enrollment.next_step_at = datetime.now(timezone.utc) + timedelta(hours=delay)
                enrollment.current_step += 1  # Skip past the wait step
            else:
                enrollment.next_step_at = datetime.now(timezone.utc) + timedelta(minutes=10)

            await self.db.commit()
            return True

        logger.error("Failed to send sequence email: %s", result.get("error"))
        return False

    async def _execute_condition_step(
        self, enrollment: OutSequenceEnrollment, step: OutSequenceStep
    ) -> bool:
        """Evaluate a condition and branch.
        condition_type: opened, clicked, replied, not_opened, not_replied
        condition_branch_yes/no: step_order to jump to
        """
        # Check last send log for this contact in this sequence
        last_log_result = await self.db.execute(
            select(OutSendLog)
            .where(
                OutSendLog.sequence_id == enrollment.sequence_id,
                OutSendLog.contact_id == enrollment.contact_id,
            )
            .order_by(OutSendLog.sent_at.desc())
            .limit(1)
        )
        last_log = last_log_result.scalar_one_or_none()

        condition_met = False
        if last_log:
            if step.condition_type == "replied":
                condition_met = last_log.replied_at is not None
            elif step.condition_type == "not_replied":
                condition_met = last_log.replied_at is None
            elif step.condition_type == "opened":
                condition_met = last_log.opened_at is not None
            elif step.condition_type == "not_opened":
                condition_met = last_log.opened_at is None

        # Branch
        if condition_met and step.condition_branch_yes:
            enrollment.current_step = step.condition_branch_yes
        elif not condition_met and step.condition_branch_no:
            enrollment.current_step = step.condition_branch_no
        else:
            enrollment.current_step += 1  # Default: advance linearly

        enrollment.next_step_at = datetime.now(timezone.utc)
        await self.db.commit()
        return True

    async def _get_sequence(self, sequence_id) -> OutSequence | None:
        result = await self.db.execute(
            select(OutSequence).where(OutSequence.id == sequence_id)
        )
        return result.scalar_one_or_none()

    async def _get_contact(self, contact_id):
        """Fetch a SalesContact by ID. Returns the ORM model or None."""
        from app.modules.sales.models import SalesContact

        result = await self.db.execute(
            select(SalesContact).where(SalesContact.id == contact_id)
        )
        return result.scalar_one_or_none()
