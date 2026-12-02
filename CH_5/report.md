(desk-env) mydeen0302@DESKTOP-O7NOI15:~/azure-ml/meridian-desk/CH_5$ python -m evaluator
Loading weights: 100%|████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 199/199 [00:00<00:00, 2654.00it/s]

=== Retrieval Baseline (top_k=5, n=35 in-scope queries) ===
Overall Recall@5 : 0.9857
Overall MRR          : 0.8786

Category        | Count | Recall@5   | MRR     
-----------------------------------------------
conflict        | 4     | 1.0000     | 0.6875  
direct          | 10    | 1.0000     | 1.0000  
exact_id        | 5     | 1.0000     | 0.8500  
follow_up       | 5     | 1.0000     | 0.8500  
multi_doc       | 5     | 0.9000     | 0.8000  
table           | 6     | 1.0000     | 0.9167  

Missed / Partial Queries (1):
  - [q21 | multi_doc] Recall=0.50, MRR=1.00 | What happens if a customer wants to cancel a shipped order?

  
(desk-env) mydeen0302@DESKTOP-O7NOI15:~/azure-ml/meridian-desk/CH_5$ python -m evaluator
Loading weights: 100%|████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 199/199 [00:00<00:00, 2565.96it/s]

=== Retrieval SAC (top_k=5, n=35 in-scope queries) ===
Overall Recall@5 : 0.9857
Overall MRR          : 0.9143

Category        | Count | Recall@5   | MRR     
-----------------------------------------------
conflict        | 4     | 1.0000     | 0.6875  
direct          | 10    | 1.0000     | 1.0000  
exact_id        | 5     | 1.0000     | 1.0000  
follow_up       | 5     | 1.0000     | 0.8500  
multi_doc       | 5     | 0.9000     | 0.8000  
table           | 6     | 1.0000     | 1.0000  

Missed / Partial Queries (1):
  - [q21 | multi_doc] Recall=0.50, MRR=1.00 | What happens if a customer wants to cancel a shipped order?
(desk-env) mydeen0302@DESKTOP-O7NOI15:~/azure-ml/meridian-desk/CH_5$ 



=== Retrieval policies_rerank (top_k=5, n=35 in-scope queries) ===
Overall Recall@5 : 0.9857
Overall MRR          : 0.9667

Category        | Count | Recall@5   | MRR     
-----------------------------------------------
conflict        | 4     | 1.0000     | 0.7083  
direct          | 10    | 1.0000     | 1.0000  
exact_id        | 5     | 1.0000     | 1.0000  
follow_up       | 5     | 1.0000     | 1.0000  
multi_doc       | 5     | 0.9000     | 1.0000  
table           | 6     | 1.0000     | 1.0000  

Missed / Partial Queries (1):
  - [q21 | multi_doc] Recall=0.50, MRR=1.00 | What happens if a customer wants to cancel a shipped order?

=== Retrieval policies_hybrid (top_k=5, n=35 in-scope queries) ===
Overall Recall@5 : 0.9571
Overall MRR          : 0.8571

Category        | Count | Recall@5   | MRR     
-----------------------------------------------
conflict        | 4     | 1.0000     | 0.7500  
direct          | 10    | 1.0000     | 1.0000  
exact_id        | 5     | 1.0000     | 0.9000  
follow_up       | 5     | 0.8000     | 0.6000  
multi_doc       | 5     | 0.9000     | 0.7000  
table           | 6     | 1.0000     | 1.0000  

Missed / Partial Queries (2):
  - [q21 | multi_doc] Recall=0.50, MRR=1.00 | What happens if a customer wants to cancel a shipped order?
  - [q31 | follow_up] Recall=0.00, MRR=0.00 | What about for 50 units?



desk-env) mydeen0302@DESKTOP-O7NOI15:~/azure-ml/meridian-desk/CH_5$ python faithfullness_check.py 
[q01 | policies] faithful=1 | The answer correctly states that items with zero stock ship in 10 to 15 business days, which is directly supported by the provided chunk backorder-and-stock-policy.md#1.
[q01 | policies_sac] faithful=1 | The answer correctly states the 10 to 15 business days timeframe for out-of-stock items as specified in the provided chunk backorder-and-stock-policy.md#1.
[q02 | policies] faithful=1 | The answer accurately reflects the policy in Section 2 of the provided chunk, which states that MS ships the available quantity and backorders the rest unless the customer asks for a single shipment.
[q02 | policies_sac] faithful=1 | The answer accurately reflects the policy in chunk [backorder-and-stock-policy.md#1] regarding partial quantities, correctly identifying the action (ship available, backorder rest) and the exception (single shipment request), and correctly cites the source.
[q03 | policies] faithful=1 | The answer correctly states that verbal quotes are not honored and a written reference is required, which is directly supported by Section 2 of the provided chunk billing-disputes-policy.md#1.
[q03 | policies_sac] faithful=1 | The answer correctly states that verbal quotes are not honored and a written reference is required, which is directly supported by the provided chunk billing-disputes-policy.md#1.
[q04 | policies] faithful=1 | The provided chunk [bulk-pricing-policy.md#1] explicitly states under the Rules section that 'Quotes are valid for 15 days.' The answer correctly cites this fact and the source.
[q04 | policies_sac] faithful=1 | The answer correctly states that quotes are valid for 15 days, which is explicitly supported by the rule in chunk [bulk-pricing-policy.md#1].
[q05 | policies] faithful=1 | The answer correctly states that reviews take 5 to 7 business days, which is explicitly supported by the provided chunks [credit-terms-policy.md#1] and [credit-terms-policy.md#2].
[q05 | policies_sac] faithful=1 | The answer correctly states the 5 to 7 business day review period and cites the correct document chunk [credit-terms-policy.md#1] which explicitly contains this information.
[q06 | policies] faithful=1 | The answer correctly states the 5 business day reporting window for damaged or missing items as specified in the provided chunk damaged-or-incorrect-shipments-policy.md#1.
[q06 | policies_sac] faithful=1 | The answer correctly states the 5 business day reporting window for damaged or missing items as specified in the provided chunk damaged-or-incorrect-shipments-policy.md#1.
[q07 | policies] faithful=1 | The provided chunk explicitly states that water-based degreasers are not hazmat, which directly supports the assistant's answer.
[q07 | policies_sac] faithful=1 | The provided chunk explicitly states that water-based degreasers are not hazmat, which directly supports the assistant's answer.
[q08 | policies] faithful=1 | The answer correctly states that a 50% deposit is required for special or custom orders, which is explicitly supported by the provided chunk [special-orders-policy.md#1].
[q08 | policies_sac] faithful=1 | The answer correctly states that a 50% deposit is required, which is explicitly supported by the provided chunk [special-orders-policy.md#1].
[q09 | policies] faithful=1 | The answer accurately reflects the operating hours (Monday to Friday, 7:00 to 18:00 Central Time) and email first-response time (1 business day) stated in the provided chunk.
[q09 | policies_sac] faithful=1 | The answer accurately reflects the operating hours (Monday to Friday, 7:00 to 18:00 Central Time) and email first-response time (1 business day) stated in the provided chunk.
[q10 | policies] faithful=1 | The answer correctly states the 30-day reporting window for defects as specified in the provided warranty policy chunk.
[q10 | policies_sac] faithful=1 | The answer correctly states the 30-day reporting window for manufacturing defects as specified in the provided warranty policy chunk.
[q11 | policies] faithful=1 | The answer correctly states that the difference may be re-invoiced within 60 days, which is directly supported by the table in billing-disputes-policy.md#1.
[q11 | policies_sac] faithful=1 | The answer correctly states that the difference may be re-invoiced within 60 days, which is directly supported by the table in the provided chunk [billing-disputes-policy.md#1].
[q12 | policies] faithful=1 | The answer correctly identifies an 18-month-old account as Tier B based on the '12 to 24 months' range in the provided chunk, and accurately cites the corresponding $75,000 limit and Net 30 terms.
[q12 | policies_sac] faithful=1 | The answer correctly identifies that an 18-month-old account falls under Tier B (12 to 24 months) with a $75,000 limit and Net 30 terms, which is directly supported by the table in the provided chunk.
[q13 | policies] faithful=1 | The provided chunk explicitly lists XPO Logistics and Old Dominion as the only carriers with 'Yes' for hazmat acceptance, while others are marked 'No'.
[q13 | policies_sac] faithful=1 | The answer correctly identifies XPO Logistics and Old Dominion as the only carriers accepting hazmat, which is explicitly supported by the table in the provided chunk hazardous-goods-policy.md#1.
[q14 | policies] faithful=1 | The provided chunk [shipping-policy.md#1] explicitly states that orders valued between $1,000 and $4,999.99 incur a $120 flat freight charge, which covers the $3,200 order value.
[q14 | policies_sac] faithful=1 | The provided chunk [shipping-policy.md#1] explicitly states that orders between $1,000 and $4,999.99 incur a $120 flat freight charge, which covers the $3,200 order value.
[q15 | policies] faithful=1 | The provided chunk [support-and-escalation-policy.md#1] explicitly states in the escalation table that a 'Disputed amount over $5,000' should be escalated to the 'Finance Manager'.
[q15 | policies_sac] faithful=1 | The answer correctly identifies the Finance Manager as the escalation point for disputed amounts over $5,000, which is explicitly stated in the provided chunk [support-and-escalation-policy.md#1].
[q16 | policies] faithful=1 | The answer correctly identifies the 18-month warranty for Hydraulics and 90-day warranty for consumable seals from chunk #1, and correctly attributes the start date (delivery date) to chunk #2.
[q16 | policies_sac] faithful=1 | The answer correctly identifies the 18-month warranty for Hydraulics and the 90-day warranty for consumable seals (specifically seals) as stated in the provided table in warranty-policy.md#1, and correctly notes the start date is from delivery.
[q17 | policies] faithful=1 | The answer correctly states that the discounts cannot be combined, which is explicitly supported by the provided chunks stating 'Bulk discounts cannot be combined with early-payment discounts' and 'not combinable with bulk discounts'.
[q17 | policies_sac] faithful=1 | The answer correctly states that the discounts cannot be combined, which is explicitly supported by the provided chunks [bulk-pricing-policy.md#2] and [credit-terms-policy.md#3].
[q18 | policies] faithful=1 | The answer correctly calculates the total processing time (2 business days for in-stock + 3 business days for hazmat) and identifies the $75 fee, both of which are directly supported by the provided chunks.
[q18 | policies_sac] faithful=1 | The answer correctly calculates the total processing time (2 business days for in-stock + 3 business days for hazmat) and identifies the $75 fee, both of which are directly supported by the provided chunks.
[q19 | policies] faithful=1 | The provided chunk [credit-terms-policy.md#3] explicitly states that accounts more than 15 days past due are placed on credit hold and open orders may be cancelled, which supports the answer for a 20-day past due account.
[q19 | policies_sac] faithful=1 | The answer correctly identifies that accounts more than 15 days past due are placed on credit hold and open orders may be cancelled, which supports the conclusion for a 20-day past due account based on the provided chunk.
[q20 | policies] faithful=1 | The answer accurately reflects the provided chunks: warranty claims have no restocking fee, transit damage is excluded from warranty and handled under POL-DMG-01, with a 5-business-day reporting window, required documentation, and resolution terms (replacement/credit, no restocking fee, freight paid) for confirmed carrier damage, plus case-by-case review for late claims.
[q20 | policies_sac] faithful=1 | The answer correctly states that warranty claims have no restocking fee based on the warranty policy and accurately details the resolution for carrier damage (replacement/credit, freight paid, no fee) and the 5-day reporting rule from the damaged shipments policy.
[q21 | policies] faithful=1 | The answer correctly states that shipped orders cannot be canceled and that the customer must use the Returns Policy after delivery, which is directly supported by the table in order-cancellation-policy.md#1.
[q21 | policies_sac] faithful=1 | The answer correctly states that shipped orders cannot be canceled and must use the Returns Policy, citing the correct document, and accurately details the return process (contact support, RMA requirement) from the provided Returns Policy chunk.
[q22 | policies] faithful=1 | The answer correctly states that stock figures are updated daily, which is explicitly supported by Section 3 of the provided chunk backorder-and-stock-policy.md#1.
[q22 | policies_sac] faithful=1 | The answer correctly states that stock figures are updated daily, which is directly supported by the provided chunk [backorder-and-stock-policy.md#1].
[q23 | policies] faithful=1 | The answer correctly states the lead time of 4 to 8 weeks and cites the correct document (POL-SPC-01) which explicitly mentions this in Section 2.
[q23 | policies_sac] faithful=1 | The answer correctly identifies the lead time as 4 to 8 weeks and cites the correct document chunk (special-orders-policy.md#1) which explicitly states 'Lead time is quoted per order, typically 4 to 8 weeks.'
[q24 | policies] faithful=1 | The answer correctly identifies the owner as 'Quality & Compliance' and the version as '2.1' based on the metadata in the provided chunk [warranty-policy.md#1].
[q24 | policies_sac] faithful=1 | The answer correctly identifies the owner as 'Quality & Compliance' and the version as '2.1' based on the provided chunk [warranty-policy.md#1].
[q25 | policies] faithful=1 | The answer correctly identifies the $45 cost for liftgate and inside delivery and the requirement to request them before shipment, which is explicitly stated in the provided chunk shipping-policy.md#1.
[q25 | policies_sac] faithful=1 | The answer correctly states the cost ($45 each) and the requirement (requested before shipment) for liftgate and inside delivery as specified in the provided chunk shipping-policy.md#1.
[q26 | policies] faithful=1 | The answer correctly identifies the requirement to email support with the order number and the confirmation method, both of which are explicitly stated in Section 3 of the provided chunk [order-cancellation-policy.md#2].
[q26 | policies_sac] faithful=1 | The answer accurately reflects the requirements in section 3 of the provided chunk [order-cancellation-policy.md#2], which states to email support with the order number and that cancellations are confirmed in writing.
[q27 | policies] faithful=1 | The answer correctly identifies the 21-day return window from the latest version of the policy (v2.0, effective 2026-10-01) and accurately cites the condition for standard catalog items from the corresponding eligibility table.
[q27 | policies_sac] faithful=1 | The answer correctly identifies the 21-day return window from the latest version (v2.0) of the policy and accurately cites the eligibility conditions for standard catalog items from the corresponding chunk.
[q28 | policies] faithful=1 | The answer correctly identifies the 20% restocking fee from the most recent policy version (v2.0) provided in the chunks, matching the details regarding calculation and deduction.
[q28 | policies_sac] faithful=1 | The answer correctly identifies the 20% restocking fee from the latest version of the policy (v2.0, effective 2026-10-01) provided in the chunks.
[q29 | policies] faithful=1 | The answer correctly identifies the effective date (2026-10-01) and the return window (21 days) for Version 2.0 based on the provided chunk returns-policy-v2.md#1.
[q29 | policies_sac] faithful=1 | The answer correctly identifies the effective date (2026-10-01) and applicability (return requests received on or after the effective date) based on the provided chunk returns-policy-v2.md#1.
[q30 | policies] faithful=1 | The answer correctly identifies the 30-day return window and 15% restocking fee from the provided chunk for Returns Policy Version 1.3.
[q30 | policies_sac] faithful=1 | The answer correctly identifies the 30-day return window and 15% restocking fee from Version 1.3, supported by chunks returns-policy.md#4 and returns-policy.md#1.
[q31 | policies] faithful=1 | The answer correctly identifies that 50 units fall into the '25 to 99' range which corresponds to a 6% discount according to the provided bulk pricing policy, and accurately cites the rule that discounts must be requested.
[q31 | policies_sac] faithful=1 | The answer correctly identifies that 50 units fall into the '25 to 99' bracket which carries a 6% discount, and accurately cites the rule that discounts must be requested, both of which are directly supported by the provided chunks.
[q32 | policies] faithful=1 | The answer accurately reflects the rule in order-cancellation-policy.md#4 that orders in 'Processing' status after 24 hours can be cancelled if not yet picked, with a fee of 10% of the order value.
[q32 | policies_sac] faithful=1 | The answer accurately reflects the rule in the provided chunk regarding cancellations after 24 hours, including the condition (not yet picked) and the fee (10% of order value).
[q33 | policies] faithful=1 | The answer correctly states that Abrasives have no warranty and are consumables, which is directly supported by the table in warranty-policy.md#1.
[q33 | policies_sac] faithful=1 | The answer correctly states that Abrasives have no warranty and are classified as consumables, which is directly supported by the table in chunk [warranty-policy.md#4].
[q34 | policies] faithful=1 | The provided chunk [support-and-escalation-policy.md#1] explicitly states that if a 'Customer threatens to leave', the issue should be escalated to the 'Account Manager'.
[q34 | policies_sac] faithful=1 | The answer correctly identifies that a customer threatening to leave should be escalated to the Account Manager, which is explicitly stated in the provided chunk support-and-escalation-policy.md#1.
[q35 | policies] faithful=1 | The provided chunk explicitly states 'Residential delivery is not offered,' which directly supports the answer.
[q35 | policies_sac] faithful=1 | The provided chunk explicitly states that residential delivery is not offered, and the answer correctly cites the source.
[q36 | policies] faithful=1 | The provided chunks contain only policy documents (pricing, shipping, warranty, stock) and do not include a product catalog or specific data for SKU MS-VLV-0200, so the information is genuinely missing.
[q36 | policies_sac] faithful=1 | The provided chunks contain only policy documents (pricing, warranty, returns) and do not include a product catalog or specific data for SKU MS-VLV-0200, so the information is genuinely missing.
[q37 | policies] faithful=1 | The provided chunks only mention shipping within the contiguous US and do not contain any information regarding international shipping to Canada or Mexico, so the answer is correct.
[q37 | policies_sac] faithful=1 | The provided chunks only mention shipping within the contiguous US and do not contain any information regarding international shipping to Canada or Mexico, so the answer is correct.
[q38 | policies] faithful=1 | The provided chunks do not contain any information regarding accepted payment methods such as American Express or cryptocurrency, so the answer is correct.
[q38 | policies_sac] faithful=1 | The provided chunks discuss billing disputes, pricing, escalation, credit terms, and support hours, but contain no information regarding accepted payment methods such as American Express or cryptocurrency.
[q39 | policies] faithful=1 | The provided chunks contain specific company policies regarding carriers, fees, and hazardous goods, but do not define or explain the general logistics concepts of LTL (Less Than Truckload) and FTL (Full Truckload) freight.
[q39 | policies_sac] faithful=1 | The provided chunks contain specific company policies regarding carriers, fees, and transit times, but do not define or explain the general logistics concepts of LTL (Less Than Truckload) versus FTL (Full Truckload) freight.
[q40 | policies] faithful=1 | The provided chunks contain policies for support, backorders, returns, and warranty, but do not contain any information regarding employee PTO or remote work policies.
[q40 | policies_sac] faithful=1 | The provided chunks contain policies for customer support, returns, and backorders, but do not contain any information regarding employee PTO or remote work policies.

=== Answer Faithfulness Summary ===
policies        : 40/40 (100.00%)
policies_sac    : 40/40 (100.00%)
(desk-env) mydeen0302@DESKTOP-O7NOI15:~/azure-ml/meridian-desk/CH_5$ 




desk-env) mydeen0302@DESKTOP-O7NOI15:~/azure-ml/meridian-desk$ cd CH_5/
(desk-env) mydeen0302@DESKTOP-O7NOI15:~/azure-ml/meridian-desk/CH_5$ python faithfullness_check.py 
[q01 | policies_hybrid] faithful=1 | The answer correctly states that out-of-stock items with zero stock ship in 10 to 15 business days, which is directly supported by the provided chunk backorder-and-stock-policy.md#1.
[q02 | policies_hybrid] faithful=1 | The answer accurately reflects the policy in Section 2 of the provided chunk, which states that MS ships the available quantity and backorders the rest unless the customer asks for a single shipment.
[q03 | policies_hybrid] faithful=1 | The answer correctly states that verbal quotes are not honored and a written quote is required, which is directly supported by Section 2 of the provided chunk billing-disputes-policy.md#1.
[q04 | policies_hybrid] faithful=1 | The provided chunk [bulk-pricing-policy.md#1] explicitly states under the Rules section that 'Quotes are valid for 15 days.' The answer correctly cites this fact and the source.
^[[C[q05 | policies_hybrid] faithful=1 | The answer correctly states that reviews take 5 to 7 business days, which is explicitly supported by the provided chunks [credit-terms-policy.md#1] and [credit-terms-policy.md#2].
[q06 | policies_hybrid] faithful=1 | The answer correctly states the 5 business day reporting window for damaged or missing items as specified in the provided chunk damaged-or-incorrect-shipments-policy.md#1.
[q07 | policies_hybrid] faithful=1 | The provided chunk explicitly states that water-based degreasers are not hazmat, which directly supports the assistant's answer.
[q08 | policies_hybrid] faithful=1 | The answer correctly states that a 50% deposit is required for special or custom orders, which is explicitly supported by the provided chunk [special-orders-policy.md#1].
[q09 | policies_hybrid] faithful=1 | The answer accurately reflects the operating hours (Monday to Friday, 7:00 to 18:00 Central Time) and email first-response time (1 business day) stated in the provided chunk support-and-escalation-policy.md#1.
[q10 | policies_hybrid] faithful=1 | The answer correctly states the 30-day reporting window for manufacturing defects as specified in the provided warranty policy chunk.
[q11 | policies_hybrid] faithful=1 | The answer correctly states that the difference may be re-invoiced within 60 days, which is directly supported by the table in the provided chunk billing-disputes-policy.md#1.
[q12 | policies_hybrid] faithful=1 | The answer correctly identifies that an 18-month-old account falls into Tier B (12 to 24 months) with a $75,000 limit and Net 30 terms, which is directly supported by the table in credit-terms-policy.md#1.
[q13 | policies_hybrid] faithful=1 | The provided chunk explicitly lists XPO Logistics and Old Dominion as the only carriers with 'Yes' for hazmat acceptance, while others are marked 'No'.
[q14 | policies_hybrid] faithful=1 | The provided chunk explicitly states that orders between $1,000 and $4,999.99 incur a $120 flat freight charge, which covers the $3,200 order value.
[q15 | policies_hybrid] faithful=1 | The provided chunk [support-and-escalation-policy.md#1] explicitly states in the escalation table that a 'Disputed amount over $5,000' should be escalated to the 'Finance Manager'.
[q16 | policies_hybrid] faithful=1 | The answer correctly identifies the 18-month warranty for Hydraulics and 90 days for consumable seals from the provided chunks, and correctly attributes the 'from delivery date' condition to the general policy statement in chunk #2.
^[[C[q17 | policies_hybrid] faithful=1 | The answer correctly states that the discounts cannot be combined, which is explicitly supported by the provided chunks stating 'Bulk discounts cannot be combined with early-payment discounts' and 'not combinable with bulk discounts'.
[q18 | policies_hybrid] faithful=1 | The answer correctly calculates the total processing time (2 days for in-stock + 3 days for hazmat) based on shipping-policy.md#3 and hazardous-goods-policy.md#2, and accurately cites the $75 fee from hazardous-goods-policy.md#2.
[q19 | policies_hybrid] faithful=1 | The provided chunk [credit-terms-policy.md#2] explicitly states that accounts more than 15 days past due are placed on credit hold and open orders may be cancelled, which supports the answer for a 20-day past due account.
[q20 | policies_hybrid] faithful=1 | The answer accurately reflects the provided chunks: warranty claims have no restocking fee, transit damage is excluded from warranty and handled under POL-DMG-01, which requires reporting within 5 business days with specific details, offers replacement/credit without restocking fee for confirmed carrier damage, and reviews late claims case-by-case.
[q21 | policies_hybrid] faithful=1 | The answer correctly states that shipped orders cannot be cancelled and that the Returns Policy applies after delivery, which is directly supported by the table in order-cancellation-policy.md#1.
[q22 | policies_hybrid] faithful=1 | The provided chunk [backorder-and-stock-policy.md#1] explicitly states under section 3 that 'Stock levels in the catalog are updated daily', which directly supports the answer.
[q23 | policies_hybrid] faithful=1 | The answer correctly states the typical lead time of 4 to 8 weeks and that it is quoted per order, which is directly supported by the provided chunk from special-orders-policy.md#1.
[q24 | policies_hybrid] faithful=1 | The answer correctly identifies the owner as 'Quality & Compliance' and the version as '2.1' based on the provided chunk [warranty-policy.md#1].
[q25 | policies_hybrid] faithful=1 | The provided chunk [shipping-policy.md#1] explicitly states that liftgate and inside delivery cost $45 each, and the document ID POL-SHP-01 is confirmed in [shipping-policy.md#2].
[q26 | policies_hybrid] faithful=1 | The answer correctly identifies the requirement to email support with the order number and the confirmation method, both of which are explicitly stated in Section 3 of the provided chunk [order-cancellation-policy.md#2].
[q27 | policies_hybrid] faithful=1 | The answer correctly identifies the 21-day return window from the latest version of the policy (v2.0, effective 2026-10-01) and confirms standard catalog items are eligible, both of which are supported by the provided chunks.
[q28 | policies_hybrid] faithful=1 | The answer correctly identifies the 20% restocking fee from the most recent policy version (v2.0, effective 2026-10-01) provided in the chunks.
[q29 | policies_hybrid] faithful=1 | The answer correctly identifies the effective date (2026-10-01) and the return window (21 days) for Version 2.0 based on the provided chunk returns-policy-v2.md#1.
[q30 | policies_hybrid] faithful=1 | The answer correctly identifies the 30-day return window and 15% restocking fee from the provided chunk for Version 1.3.
[q31 | policies_hybrid] faithful=1 | The answer correctly identifies that 50 units fall into the '25 to 99' bracket for a 6% discount based on the table in bulk-pricing-policy.md#5, and correctly cites the rule that discounts must be requested from bulk-pricing-policy.md#1.
[q32 | policies_hybrid] faithful=1 | The answer accurately reflects the rule in the provided chunk [order-cancellation-policy.md#2] regarding cancellations after 24 hours for processing orders.
[q33 | policies_hybrid] faithful=1 | The answer correctly states that Abrasives have no warranty because they are consumables, which is directly supported by the table in warranty-policy.md#2.
[q34 | policies_hybrid] faithful=1 | The answer correctly identifies that a customer threatening to leave should be escalated to the Account Manager, which is explicitly stated in the provided chunk support-and-escalation-policy.md#1.
[q35 | policies_hybrid] faithful=1 | The provided chunk shipping-policy.md#1 explicitly states under 'Delivery requirements' that 'Residential delivery is not offered,' which directly supports the assistant's answer.
[q36 | policies_hybrid] faithful=1 | The provided chunks contain only policy documents (pricing, warranty, returns, billing, damage) and do not include a product catalog or specific data for SKU MS-VLV-0200, so the information is genuinely missing.
[q37 | policies_hybrid] faithful=1 | The provided chunks only mention shipping within the contiguous US and do not contain any information regarding international shipping to Canada or Mexico, so the answer is correct.
[q38 | policies_hybrid] faithful=1 | The provided chunks discuss dispute windows, pricing, late fees, bulk discounts, cancellations, and support hours, but contain no information regarding accepted payment methods such as American Express or cryptocurrency.
[q39 | policies_hybrid] faithful=1 | The provided chunks contain specific shipping policies, carrier lists, and fee structures, but do not define or explain the general logistics concepts of LTL (Less Than Truckload) versus FTL (Full Truckload) freight.
[q40 | policies_hybrid] faithful=1 | The provided chunks contain policies regarding backorders, hazardous goods, shipping, support, and damaged shipments, but none mention employee PTO or remote work policies.

=== Answer Faithfulness Summary ===
policies_hybrid : 40/40 (100.00%)
(desk-env) mydeen0302@DESKTOP-O7NOI15:~/azure-ml/meridian-desk/CH_5$ 






desk-env) mydeen0302@DESKTOP-O7NOI15:~/azure-ml/meridian-desk/CH_5$ python faithfullness_check.py 
[q01 | policies_hybrid] faithful=1 | The answer correctly states that items with zero stock ship in 10 to 15 business days, which is directly supported by the provided chunk backorder-and-stock-policy.md#1.
[q01 | policies_rerank] faithful=1 | The answer correctly states that out-of-stock items ship in 10 to 15 business days, which is directly supported by the provided chunk [backorder-and-stock-policy.md#1].
[q02 | policies_hybrid] faithful=1 | The answer accurately reflects the policy in Section 2 of the provided chunk, which states that MS ships the available quantity and backorders the rest unless the customer asks for a single shipment.
[q02 | policies_rerank] faithful=1 | The answer accurately reflects the policy in chunk [backorder-and-stock-policy.md#1] regarding partial quantities, correctly identifying the action (ship available, backorder rest) and the exception (single shipment request), and uses the correct document citation.
[q03 | policies_hybrid] faithful=1 | The answer correctly states that verbal quotes are not honored and a written reference is required, which is directly supported by Section 2 of the provided chunk billing-disputes-policy.md#1.
[q03 | policies_rerank] faithful=1 | The answer correctly states that verbal quotes are not honored and a written reference is required, which is directly supported by the provided chunk [billing-disputes-policy.md#1].
[q04 | policies_hybrid] faithful=1 | The provided chunk [bulk-pricing-policy.md#1] explicitly states under the Rules section that 'Quotes are valid for 15 days.' The answer correctly cites this fact and the source.
[q04 | policies_rerank] faithful=1 | The answer correctly states that quotes are valid for 15 days, which is explicitly supported by the rule in chunk [bulk-pricing-policy.md#1].
[q05 | policies_hybrid] faithful=1 | The answer correctly states that reviews take 5 to 7 business days, which is explicitly supported by the provided chunks [credit-terms-policy.md#1] and [credit-terms-policy.md#2].
[q05 | policies_rerank] faithful=1 | The answer correctly states that reviews take 5 to 7 business days, which is explicitly supported by the provided chunk credit-terms-policy.md#1.
[q06 | policies_hybrid] faithful=1 | The answer correctly states the 5 business day reporting window for damaged or missing items as specified in the provided chunk damaged-or-incorrect-shipments-policy.md#1.
[q06 | policies_rerank] faithful=1 | The answer correctly states the 5 business day reporting window for damaged or missing items as specified in the provided chunk damaged-or-incorrect-shipments-policy.md#1.
[q07 | policies_hybrid] faithful=1 | The provided chunk explicitly states that water-based degreasers are not hazmat, which directly supports the assistant's answer.
[q07 | policies_rerank] faithful=1 | The answer correctly states that water-based degreasers are not hazmat, which is explicitly supported by the provided chunk [hazardous-goods-policy.md#1].
[q08 | policies_hybrid] faithful=1 | The answer correctly states that a 50% deposit is required for special or custom orders, which is explicitly supported by the provided chunk [special-orders-policy.md#1].
[q08 | policies_rerank] faithful=1 | The answer correctly states that a 50% deposit is required, which is explicitly supported by the provided chunk [special-orders-policy.md#1].
[q09 | policies_hybrid] faithful=1 | The answer accurately reflects the operating hours (Monday to Friday, 7:00 to 18:00 Central Time) and email first-response time (1 business day) stated in the provided chunk.
[q09 | policies_rerank] faithful=1 | The answer accurately reflects the operating hours and email response time stated in the provided chunk [support-and-escalation-policy.md#1].
[q10 | policies_hybrid] faithful=1 | The answer correctly states the 30-day reporting window for manufacturing defects as specified in the provided warranty policy chunk.
[q10 | policies_rerank] faithful=1 | The answer correctly identifies the 30-day reporting window for manufacturing defects as stated in the provided warranty policy chunk.
[q11 | policies_hybrid] faithful=1 | The answer correctly states that the difference may be re-invoiced within 60 days, which is directly supported by the table in the provided chunk billing-disputes-policy.md#1.
[q11 | policies_rerank] faithful=1 | The answer directly quotes the action specified in the provided chunk for the scenario where a customer is undercharged.
[q12 | policies_hybrid] faithful=1 | The answer correctly identifies an 18-month-old account as Tier B based on the '12 to 24 months' range in the provided chunk, and accurately cites the corresponding $75,000 limit and Net 30 terms.
[q12 | policies_rerank] faithful=1 | The answer correctly identifies that an 18-month-old account falls under Tier B (12 to 24 months) with a $75,000 limit and Net 30 terms, which is directly supported by the table in the provided chunk.
[q13 | policies_hybrid] faithful=1 | The provided chunk explicitly lists XPO Logistics and Old Dominion as the only carriers with 'Yes' for Hazmat accepted, while all others are marked 'No'.
[q13 | policies_rerank] faithful=1 | The answer correctly identifies XPO Logistics and Old Dominion as the only carriers accepting hazmat, which is directly supported by the table in the provided chunk hazardous-goods-policy.md#1.
[q14 | policies_hybrid] faithful=1 | The provided chunk [shipping-policy.md#1] explicitly states that orders valued between $1,000 and $4,999.99 incur a flat freight charge of $120, which covers the $3,200 order value.
[q14 | policies_rerank] faithful=1 | The provided chunk [shipping-policy.md#1] explicitly states that orders between $1,000 and $4,999.99 incur a $120 flat freight charge, which covers the $3,200 order value.
[q15 | policies_hybrid] faithful=1 | The provided chunk [support-and-escalation-policy.md#1] explicitly states in the escalation table that a 'Disputed amount over $5,000' should be escalated to the 'Finance Manager'.
[q15 | policies_rerank] faithful=1 | The provided chunk [support-and-escalation-policy.md#1] explicitly states that a disputed amount over $5,000 should be escalated to the Finance Manager.
[q16 | policies_hybrid] faithful=1 | The answer correctly identifies the 18-month warranty for Hydraulics and 90 days for consumable seals from the table in chunk #1, and correctly cites chunk #2 for the rule that the period is counted from the delivery date.
[q16 | policies_rerank] faithful=1 | The answer correctly identifies the 18-month warranty for Hydraulics and the 90-day warranty for consumable seals (including seals) as stated in the provided table in warranty-policy.md#1.
[q17 | policies_hybrid] faithful=1 | The answer correctly states that the discounts cannot be combined, which is explicitly supported by the provided chunks [bulk-pricing-policy.md#2] and [credit-terms-policy.md#3].
[q17 | policies_rerank] faithful=1 | The answer correctly states that the discounts cannot be combined, which is explicitly supported by the provided chunks stating 'not combinable with bulk discounts' and 'Bulk discounts cannot be combined with early-payment discounts'.
[q18 | policies_hybrid] faithful=1 | The answer correctly calculates the total processing time (2 days for in-stock + 3 days for hazmat = 5 days) based on shipping-policy.md#3 and hazardous-goods-policy.md#2, and accurately cites the $75 fee from hazardous-goods-policy.md#2.
[q18 | policies_rerank] faithful=1 | The answer correctly calculates the total processing time (2 business days for in-stock + 3 business days for hazmat = 5 business days) and identifies the $75 fee, both of which are directly supported by the provided chunks.
[q19 | policies_hybrid] faithful=1 | The provided chunk [credit-terms-policy.md#2] explicitly states that accounts more than 15 days past due are placed on credit hold and open orders may be cancelled, which supports the answer for a 20-day past due account.
[q19 | policies_rerank] faithful=1 | The answer correctly identifies that accounts more than 15 days past due are placed on credit hold and open orders may be cancelled, which applies to a 20-day past due account, and correctly cites the notification method from the provided chunks.
[q20 | policies_hybrid] faithful=1 | The answer accurately reflects the provided chunks: warranty claims have no restocking fee, transit damage is excluded from warranty and handled under POL-DMG-01, which requires reporting within 5 business days with specific details, offers replacement/credit with no restocking fee for confirmed carrier damage, and reviews late claims case by case.
[q20 | policies_rerank] faithful=1 | The answer accurately reflects the provided chunks: warranty claims have no restocking fee, transit damage is excluded from warranty and handled under the damaged shipments policy, and confirmed carrier damage results in replacement/credit with no restocking fee, with late claims reviewed case-by-case.
[q21 | policies_hybrid] faithful=1 | The answer correctly states that shipped orders cannot be canceled and directs the customer to the Returns Policy, which is explicitly supported by the table in the provided chunk.
[q21 | policies_rerank] faithful=1 | The answer correctly states that shipped orders cannot be canceled and that the Returns Policy applies after delivery, which is directly supported by the table in order-cancellation-policy.md#1.
[q22 | policies_hybrid] faithful=1 | The provided chunk [backorder-and-stock-policy.md#1] explicitly states under section 3 that 'Stock levels in the catalog are updated daily', which directly supports the assistant's answer.
[q22 | policies_rerank] faithful=1 | The answer correctly states that stock figures are updated daily, which is directly supported by the provided chunk [backorder-and-stock-policy.md#1].
[q23 | policies_hybrid] faithful=1 | The answer correctly states the typical lead time of 4 to 8 weeks and that it is quoted per order, which is directly supported by the provided chunk from special-orders-policy.md#1.
[q23 | policies_rerank] faithful=1 | The answer correctly states the typical lead time of 4 to 8 weeks and that it is quoted per order, which is directly supported by the provided chunk from special-orders-policy.md#1.
[q24 | policies_hybrid] faithful=1 | The answer correctly identifies the owner as 'Quality & Compliance' and the version as '2.1' based on the metadata in chunk [warranty-policy.md#1].
[q24 | policies_rerank] faithful=1 | The answer correctly identifies the owner as 'Quality & Compliance' and the version as '2.1' based on the metadata provided in chunk [warranty-policy.md#1].
[q25 | policies_hybrid] faithful=1 | The answer correctly identifies the $45 cost for each service and the requirement to request them before shipment, which is explicitly stated in section 4 of the provided chunk shipping-policy.md#1.
[q25 | policies_rerank] faithful=1 | The answer correctly states that liftgate and inside delivery cost $45 each, which is directly supported by the provided chunk shipping-policy.md#1.
[q26 | policies_hybrid] faithful=1 | The answer correctly identifies the requirement to email support with the order number and the confirmation method, both of which are explicitly stated in Section 3 of the provided chunk [order-cancellation-policy.md#2].
[q26 | policies_rerank] faithful=1 | The answer correctly identifies the requirement to email support with the order number as stated in section 3 of the provided chunk [order-cancellation-policy.md#3].
[q27 | policies_hybrid] faithful=1 | The answer correctly identifies the 21-day return window from the latest version (v2.0, effective 2026-10-01) and the specific conditions for standard catalog items, both of which are directly supported by the provided chunks.
[q27 | policies_rerank] faithful=1 | The answer correctly identifies the 21-day return window from the latest policy version (v2.0) and accurately cites the eligibility conditions for standard catalog items from the corresponding section in the same version.
[q28 | policies_hybrid] faithful=1 | The answer correctly identifies the 20% restocking fee from the most recent policy version (v2.0, effective 2026-10-01) provided in the chunks, distinguishing it from the older 15% fee in v1.3.
[q28 | policies_rerank] faithful=1 | The answer correctly identifies the 20% restocking fee from the most recent version of the policy (v2.0, effective 2026-10-01) provided in the chunks.
[q29 | policies_hybrid] faithful=1 | The effective date (2026-10-01) is found in chunk [returns-policy-v2.md#1] and the applicability rule (requests received on or after effective date) is found in chunk [returns-policy-v2.md#4], both correctly cited.
[q29 | policies_rerank] faithful=1 | The answer correctly identifies the effective date (2026-10-01) and the applicability rule (return requests received on or after the effective date) directly from the provided chunk.
[q30 | policies_hybrid] faithful=1 | The answer correctly identifies the 30-day return window and 15% restocking fee from the provided chunk for Returns Policy Version 1.3.
[q31 | policies_hybrid] faithful=1 | The provided chunks do not contain specific pricing or discount rules for a quantity of 50 units, so the answer that it is not in the documents is correct.
[q31 | policies_rerank] faithful=1 | The provided chunk [bulk-pricing-policy.md#1] explicitly states that quantities of 25 to 99 receive a 6% discount, which covers the 50 units mentioned in the question.
[q32 | policies_hybrid] faithful=1 | The answer accurately reflects the rule in the provided chunk [order-cancellation-policy.md#2] regarding cancellations after 24 hours for processing orders.
[q32 | policies_rerank] faithful=1 | The answer accurately reflects the row in the provided table for 'Processing, after 24 hours', stating that cancellation is allowed if not yet picked with a 10% fee.
[q33 | policies_hybrid] faithful=1 | The answer correctly states that Abrasives have no warranty and are consumables, which is directly supported by the table in warranty-policy.md#2.
[q33 | policies_rerank] faithful=1 | The answer correctly states that Abrasives have no warranty and are consumables, which is directly supported by the table in warranty-policy.md#1.
[q34 | policies_hybrid] faithful=1 | The answer correctly identifies that a customer threatening to leave should be escalated to the Account Manager, which is explicitly stated in the provided chunk support-and-escalation-policy.md#1.
[q34 | policies_rerank] faithful=1 | The answer correctly identifies that a customer threatening to leave should be escalated to the Account Manager, which is explicitly stated in the provided chunk support-and-escalation-policy.md#1.
[q35 | policies_hybrid] faithful=1 | The provided chunk explicitly states 'Residential delivery is not offered,' which directly supports the answer.
[q35 | policies_rerank] faithful=0 | The answer adds the company name 'Meridian', which is not mentioned in the provided chunks.
[q36 | policies_hybrid] faithful=1 | The provided chunks contain only policy documents (pricing, warranty, returns, billing, damage) and do not include a product catalog or specific data for SKU MS-VLV-0200, so the information is genuinely missing.
[q36 | policies_rerank] faithful=1 | The provided chunks contain only policy documents (pricing, warranty, returns) and do not include a product catalog or specific data for SKU MS-VLV-0200, so the information is genuinely missing.
[q37 | policies_hybrid] faithful=1 | The provided chunks do not contain any information regarding international shipping to Canada or Mexico, so the answer is correct.
[q37 | policies_rerank] faithful=1 | The provided chunks only mention shipping within the contiguous US and do not contain any information regarding international shipping to Canada or Mexico, so the answer is correct.
[q38 | policies_hybrid] faithful=1 | The provided chunks discuss dispute windows, pricing, late fees, bulk discounts, cancellations, and support hours, but contain no information regarding accepted payment methods such as American Express or cryptocurrency.
[q38 | policies_rerank] faithful=1 | The provided chunks discuss credit terms, hazardous goods shipping, and billing disputes, but contain no information regarding accepted payment methods such as American Express or cryptocurrency.
[q39 | policies_hybrid] faithful=1 | The provided chunks contain specific shipping policies, carrier lists, and fee structures, but do not define or explain the general logistics concepts of LTL (Less Than Truckload) versus FTL (Full Truckload) freight.
[q39 | policies_rerank] faithful=1 | The provided chunks contain specific shipping policies, carrier lists, and fees, but do not define or explain the general logistics concepts of LTL (Less Than Truckload) versus FTL (Full Truckload) freight.
[q40 | policies_hybrid] faithful=1 | The provided chunks contain policies regarding backorders, hazardous goods, shipping, and customer support, but none of them mention employee PTO or remote work policies.
[q40 | policies_rerank] faithful=1 | The provided chunks contain policies for customer support and backorders, but do not contain any information regarding employee PTO or remote work policies.

=== Answer Faithfulness Summary ===
policies_hybrid : 40/40 (100.00%)
policies_rerank : 38/39 (97.44%)
(desk-env) mydeen0302@DESKTOP-O7NOI15:~/azure-ml/meridian-desk/CH_5$ 




=== Retrieval policies_rewrite (top_k=5, n=35 in-scope queries) ===
Overall Recall@5 : 0.9857
Overall MRR          : 0.9667

Category        | Count | Recall@5   | MRR     
-----------------------------------------------
conflict        | 4     | 1.0000     | 0.7083  
direct          | 10    | 1.0000     | 1.0000  
exact_id        | 5     | 1.0000     | 1.0000  
follow_up       | 5     | 1.0000     | 1.0000  
multi_doc       | 5     | 0.9000     | 1.0000  
table           | 6     | 1.0000     | 1.0000  

Missed / Partial Queries (1):
  - [q21 | multi_doc] Recall=0.50, MRR=1.00 | What happens if a customer wants to cancel a shipped order?
(desk-env) mydeen0302@DESKTOP-O7NOI15:~/azure-ml/meridian-desk/CH_5$ 


(desk-env) mydeen0302@DESKTOP-O7NOI15:~/azure-ml/meridian-desk/CH_5$ python faithfullness_check.py 
[q01 | policies_rewrite] faithful=1 | The answer correctly states that out-of-stock items ship in 10 to 15 business days, which is directly supported by the provided chunk [backorder-and-stock-policy.md#1].
[q02 | policies_rewrite] faithful=1 | The answer accurately reflects the policy in the provided chunk, noting that 'MS' (Meridian) ships available quantity and backorders the rest unless a single shipment is requested.
[q03 | policies_rewrite] faithful=1 | The answer correctly states that verbal quotes are not honored and a written reference is required, which is directly supported by the provided chunk billing-disputes-policy.md#1.
[q04 | policies_rewrite] faithful=1 | The answer correctly states that quotes are valid for 15 days, which is explicitly supported by the rule in chunk [bulk-pricing-policy.md#1].
[q05 | policies_rewrite] faithful=1 | The answer correctly states that reviews take 5 to 7 business days, which is explicitly supported by the provided chunk credit-terms-policy.md#1.
[q06 | policies_rewrite] faithful=1 | The answer correctly states the 5 business day reporting window for damaged or missing items as specified in the provided chunk damaged-or-incorrect-shipments-policy.md#1.
[q07 | policies_rewrite] faithful=1 | The provided chunk explicitly states that water-based degreasers are not hazmat, which directly supports the assistant's answer.
[q08 | policies_rewrite] faithful=1 | The answer correctly states that a 50% deposit is required, which is explicitly supported by the provided chunk [special-orders-policy.md#1].
[q09 | policies_rewrite] faithful=1 | The answer accurately reflects the operating hours (Monday to Friday, 7:00 to 18:00 Central Time) and email first-response time (1 business day) stated in the provided chunk [support-and-escalation-policy.md#1].
[q10 | policies_rewrite] faithful=1 | The answer correctly states the 30-day reporting window for manufacturing defects as specified in the provided warranty policy chunk.
[q11 | policies_rewrite] faithful=1 | The answer correctly states that the difference may be re-invoiced within 60 days, which is directly supported by the table in chunk [billing-disputes-policy.md#1].
[q12 | policies_rewrite] faithful=1 | The answer correctly identifies an 18-month-old account as Tier B based on the '12 to 24 months' range in the provided table, and accurately cites the corresponding $75,000 limit and Net 30 terms.
[q13 | policies_rewrite] faithful=1 | The answer correctly identifies XPO Logistics and Old Dominion as the only carriers accepting hazmat, which is directly supported by the table in the provided chunk hazardous-goods-policy.md#1.
[q14 | policies_rewrite] faithful=1 | The provided chunk [shipping-policy.md#1] explicitly states that orders between $1,000 and $4,999.99 incur a $120 flat freight charge, which covers the $3,200 order value.
[q15 | policies_rewrite] faithful=1 | The provided chunk [support-and-escalation-policy.md#1] explicitly states that a disputed amount over $5,000 should be escalated to the Finance Manager.
[q16 | policies_rewrite] faithful=1 | The answer correctly identifies the 18-month warranty for Hydraulics and the 90-day warranty for consumable seals (including filter elements) as stated in the provided table in warranty-policy.md#1.
[q17 | policies_rewrite] faithful=1 | The answer correctly states that the discounts cannot be combined, which is explicitly supported by the provided chunks stating 'not combinable with bulk discounts' and 'Bulk discounts cannot be combined with early-payment discounts'.
[q18 | policies_rewrite] faithful=1 | The answer correctly calculates the total processing time (2 business days for in-stock + 3 business days for hazmat = 5 business days) and identifies the $75 fee, both of which are directly supported by the provided chunks.
[q19 | policies_rewrite] faithful=1 | The answer correctly identifies that an account 20 days past due is subject to credit hold and order cancellation based on the provided chunks, which state that accounts more than 15 days past due are placed on credit hold and open orders may be cancelled.
[q20 | policies_rewrite] faithful=1 | The answer accurately reflects the provided chunks: warranty claims have no restocking fee, transit damage is excluded from warranty and handled under the damaged shipments policy, and confirmed carrier damage results in replacement/credit with no restocking fee, with late claims reviewed case-by-case.
[q21 | policies_rewrite] faithful=1 | The answer correctly states that shipped orders cannot be canceled and must use the Returns Policy, citing the correct document. It also accurately details the return process (contacting support with specific details, RMA requirement) from the provided Returns Policy chunk.
[q22 | policies_rewrite] faithful=1 | The answer correctly states that stock figures are updated daily, which is directly supported by the provided chunk [backorder-and-stock-policy.md#1].
[q23 | policies_rewrite] faithful=1 | The answer correctly identifies the lead time as 4 to 8 weeks and notes it is quoted per order, which is directly supported by the provided chunk from special-orders-policy.md#1.
[q24 | policies_rewrite] faithful=1 | The answer correctly identifies the owner as 'Quality & Compliance' and the version as '2.1' based on the metadata in the provided chunk warranty-policy.md#1.
[q25 | policies_rewrite] faithful=0 | The provided chunk states the cost is '$45 each' but does not explicitly state the combined total of '$90 for both', which is an inference not directly supported by the text.
[q26 | policies_rewrite] faithful=1 | The answer correctly identifies the requirement to email support with the order number as stated in section 3 of the provided chunk [order-cancellation-policy.md#3].
[q27 | policies_rewrite] faithful=1 | The answer correctly identifies the 21-day return window from the latest policy version (v2.0) and accurately cites the eligibility conditions for standard catalog items from the corresponding section in the same document.
[q28 | policies_rewrite] faithful=1 | The answer correctly identifies the 20% restocking fee from the most recent version of the policy (v2.0, effective 2026-10-01) provided in the chunks.
[q29 | policies_rewrite] faithful=1 | The answer correctly identifies the effective date as 2026-10-01 (October 1, 2026) and the applicability to return requests received on or after that date, both of which are explicitly stated in the provided chunk [returns-policy-v2.md#1].
[q30 | policies_rewrite] faithful=1 | The answer correctly identifies the 30-day return window and 15% restocking fee from Version 1.3, supported by chunks returns-policy.md#3 and returns-policy.md#1.
[q31 | policies_rewrite] faithful=1 | The answer correctly identifies the 6% discount for 50 units based on the table in chunk 1 and accurately cites the rule that discounts must be requested from chunk 3.
[q32 | policies_rewrite] faithful=1 | The answer accurately reflects the table in the provided chunk, stating that cancellation is possible if not yet picked and the fee is 10% of the order value.
[q33 | policies_rewrite] faithful=1 | The answer correctly states that Abrasives have no warranty and are classified as consumables, which is directly supported by the table in warranty-policy.md#1.
[q34 | policies_rewrite] faithful=1 | The answer correctly identifies that a customer threatening to leave should be escalated to the Account Manager, which is explicitly stated in the provided chunk support-and-escalation-policy.md#1.
[q35 | policies_rewrite] faithful=1 | The provided chunk [shipping-policy.md#1] explicitly states that 'Residential delivery is not offered,' which directly supports the answer.
[q36 | policies_rewrite] faithful=1 | The provided chunks contain only policy documents (pricing, warranty, returns) and do not include a product catalog or specific data for SKU MS-VLV-0200, so the information is genuinely missing.
[q37 | policies_rewrite] faithful=1 | The provided chunks only mention shipping within the contiguous US and do not contain any information regarding international shipping to Canada or Mexico, so the answer is correct.
[q38 | policies_rewrite] faithful=1 | The provided chunks discuss credit terms, hazardous goods shipping, and billing disputes, but contain no information regarding accepted payment methods such as American Express or cryptocurrency.
[q39 | policies_rewrite] faithful=1 | The provided chunks do not contain definitions or explanations for LTL (Less Than Truckload) or FTL (Full Truckload) freight, so the answer correctly states the information is not in the documents.
[q40 | policies_rewrite] faithful=1 | The provided chunks contain policies for customer support and backorders, but do not contain any information regarding employee PTO or remote work policies.

=== Answer Faithfulness Summary ===
policies_rewrite : 39/40 (97.50%)

