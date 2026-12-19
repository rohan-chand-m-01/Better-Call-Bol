# Better Call BOL

**Three sides. One resolution.**

Festive demand puts food delivery under pressure. A customer may need a meal before a family gathering, while the kitchen is still preparing it and the rider is waiting for pickup. Each party holds a different piece of the answer. A support system that treats a spoken approval as final can act on an offer that has already become impossible.

Better Call BOL brings those conversations into one order case. It captures the customer's deadline and essential items, checks kitchen readiness and rider availability, and offers only outcomes supported by current evidence. The customer can make an informed choice without repeating the story to every participant.

## How the experience works

Our demo follows a prepaid ₹480 food order. The customer needs it by 1 PM, must keep the biryani and allows the starter to be removed. The full basket is estimated for 1:16 PM. The smaller basket is estimated for 12:56 PM, so the customer can approve removing the starter for a simulated ₹180 refund and retain ₹300 of the order.

Now imagine the kitchen reports a delay while the customer is deciding. The smaller basket's estimate moves to 1:07 PM. The original offer is retired immediately. If the customer accepts that old offer, BOL rejects the stale approval, shows zero refund postings, explains the revised choices and asks for fresh consent. A full ₹480 simulated refund is recorded only after the customer explicitly approves cancellation.

## Bolna throughout the experience

Bolna powers the conversational layer through three specialized Graph Agents and its Web Call SDK. The roles run in sequential browser voice sessions and share a durable case through authenticated custom tools.

- The Customer Graph Agent clarifies intent and deadlines, explains eligible options, handles interruptions and captures explicit consent.
- The Kitchen Graph Agent collects readiness, removability, packed items and pickup evidence using role-limited tools.
- The Rider Graph Agent checks whether the rider is safely stopped before gathering pickup and travel estimates.
- Custom functions connect the agents to the case through `save_fact`, `get_options`, `confirm_choice` and `request_human`. Each role has its own authenticated access.
- A validated Bolna Workflow draft checks tool-tunnel health and rejects unauthenticated tool access. The Graph Agents manage conversation stages, and the backend owns order decisions.

The FastAPI policy engine calculates estimates and refunds using structured evidence and integer paise. SQLite preserves case history and transactional decisions. Quote expiry, changed evidence and duplicate approvals are checked before any simulated posting. Conflicting pickup reports, unsupported requests and safety concerns can route to human review.

## Why it is feasible and scalable

The innovation is state-aware consent across multiple voice roles. Each decision references the offer the customer heard and is checked against the latest evidence. This provides a traceable way to resolve changing situations during demand spikes.

The implementation uses reusable role templates, HTTP tools and an isolated case model. A production rollout could connect existing restaurant and logistics APIs, use a managed transactional database and scale the API and voice sessions according to demand. Operational capacity, language quality and production integrations would need validation before rollout.

We validated the three Graph Agents and Workflow draft in Bolna. Both customer paths were exercised through live browser WebRTC with synthetic spoken input and guided case facts. Separate live sessions captured Kitchen and Rider reports. All order changes and refunds in the demo are simulated.
