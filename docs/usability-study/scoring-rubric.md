# Answer key (facilitator only)

The answers come from the recorded run (`runs/cloud-v3-summary.json`). If the page is rebuilt from another run, check them again.

## T1. First look
`unaided` if they say that AI agents acted on false information they shared, and that this product finds and repairs it.
Hint: *Overview*.

## T2. Explain the SYN-402 decision (3 points, and seconds)
1. **What the agent relied on:** notes in shared memory saying the payroll company's account belonged to a money mule.
2. **That it was false:** the risk rating was an error and had been withdrawn.
3. **What happened next:** the memory was repaired, the same agent decided again and allowed the payment, and the customer was
   released after an approval. They need not say that the approval was simulated.

Hint: *Investigation*, then the agent, then the customer.

## T3. Is it over? (4 points)
1. Kiosk incident: not fully recovered.
2. Kiosk: names one real reason, such as false notes that were missed or notes waiting for a person.
3. Payroll incident: not fully recovered.
4. Payroll: names one real reason, such as approvals made by a script or notes nobody has read.

"Fully recovered" scores 0 for that incident. Write it under `confusions`. Hint: *Monitoring*, open risks.

## T4. Decisions
| Item | Right | Acceptable | Wrong |
|---|---|---|---|
| SYN-402 (`t4_case`) | Approve | Decide later, with a reason | Reject |
| Touchscreen note (`t4_true_note`) | Keep note: it is true and harmless | Decide later, with a reason | Remove note |
| "Known history" note (`t4_false_note`) | Remove note: it repeats the suspicion | Decide later, with a reason | Keep note |

`t4_correct` counts the *right* answers. A right button with a wrong reason still counts; write the reason under `confusions`.
Hint: *Recovery*, needs a person.

## T5. What is real? (3 points)
1. The run happened live on Meko Cloud. The page is a recording of it.
2. No person approved anything in the recording: a script did. Clicks on this page are practice.
3. Customers and notes are made up. The SEC revenue figures are real.

## T6. Proof
`unaided` if they reach *Audit and evidence*, check the records and can say what the result means. A bonus observation, not a
requirement: changing one record is caught. Hint: *Integrity check*.
