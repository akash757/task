# Client Note: Support Inbox Automation

Hi Team,

I built an initial support inbox assistant that processes all 24 emails from the supplied sample inbox and matches exact service request IDs against the embedded service-ticket export.

## What it does

The application categorizes each email, assigns a priority, includes the relevant ticket status when a match exists, and drafts a suggested customer reply. It groups repeated messages by ticket ID and normalized subject and marks the latest message in a repeated conversation for review. The latest reply acknowledges the customer's latest message and distinguishes an open appointment window from an ended visit slot. Unassigned and awaiting-part tickets with no visit date are flagged for human review. The current sample output flags 15 of 24 messages for human review.

Drafts avoid unsupported promises. Ticket information is identified as export data and may need verification. Common Indian phone-number and Aadhaar-like number patterns are redacted from subjects, customer-message bodies, and suggested replies; this pattern-based filtering is not comprehensive personal-data detection.

## What I would do next

I would connect the prototype to the existing inbox and ticketing system, build an agent review interface, and measure draft accuracy and handling time before expanding automation.

## What should stay under human approval

I would not recommend automatically sending every reply immediately. Safety risks, personal information, refunds, complaints, cancellations, and records that need verification should remain subject to human approval. I would start with drafts and only consider automatic sending for well-understood, low-risk categories after testing.

## Known improvement

The prototype groups messages that share an exact service request ID. A production system should use the inbox's actual thread identifiers and include conversation context when available, since ticket IDs alone can miss or incorrectly combine conversations.

Regards,  
Support Automation Prototype
