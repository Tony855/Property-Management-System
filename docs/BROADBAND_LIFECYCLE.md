# Broadband prepaid lifecycle integrity

- A subscription can have at most one pending broadband renewal invoice at a time.
- Repeating a renewal request with the same month count returns the existing pending invoice; a different month count is rejected until the pending invoice is settled or otherwise resolved.
- Renewal creation locks the subscription row and the PostgreSQL partial unique index is the final concurrency/integrity barrier.
- Partial payment never extends service. The existing payment transaction locks the invoice and subscription; only the transition to fully paid extends `paid_until` and activates the subscription. A paid invoice cannot be settled again.
- An expired subscription is suspended by the explicit `expire_broadband_subscriptions` operation. It locks affected subscriptions and changes only `is_active`; it does not alter invoices or payment history.
- The status GET endpoint is observational and must never perform expiry writes.
- The migration refuses to proceed if multiple pending renewal invoices already exist for a subscription. It reports sample subscription IDs and preserves all invoice/payment records for manual reconciliation.
- A recurring scheduler is not deployed by this change. Operations must invoke the expiry operation from a controlled scheduled worker; automated deployment and monitoring belong to the scheduler/operations batch.
