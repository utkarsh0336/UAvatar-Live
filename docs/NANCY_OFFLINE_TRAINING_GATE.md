# Nancy Sales: Phase 2 offline training gate

**Scope:** what Nancy says (source-grounded Sales knowledge), how she says it (Sales response behavior and speech delivery), and how she reacts (face/listening/gesture motion). Phase 3 uses the resulting assets in live video calls. No live call or deployment is required to judge Phase 2.

## Offline findings

- The local Sales provider now has narrow, source-tagged overviews for UBOSS AI, UCXO and UAvatar AI. The lines are based on the company’s public site and are marked `owner_review_pending`; they are not approval to make pricing, security, integration or retention claims. The 12 local Sales unit tests passed, including grounding, multi-product ambiguity, refusal and unknown claims. Retrieval and hand-authored reply controls are not language-model fine-tuning.
- The earlier 20-step Qwen3-8B adapter scored 6/26 on a separate generation comparison versus 7/26 for the base model. It remains rejected. This pass fit a CPU intent/move candidate from 27 original development role-plays, then froze it before checking 18 separate cases. It classified 1/18 correctly, abstained on 10, and is not wired into Nancy. These are different metrics, so the scores should not be compared directly. The 27 samples are seed examples, not a sufficient general behavior training set.
- The archived gesture allowlist is empty. On 2026-12-21 the owner subsequently confirmed dataset/video consent. For the next **local motion-only experiment** we used a bounded 24-clip CREMA-D subset, keeping its legacy manifest unchanged and excluding third-party sources with incompatible terms. Neither performer likeness nor performer voice was fitted or published. The library is credited under its publisher’s ODbL/DbCL notices. No external uploads.
- The aggregate face-motion profile fit on 16 clips, with 8 held out from two distinct actors. Mean motion error went from 0.141200 to 0.129797 (~8.1% improvement), below the 10% predeclared gate. Voice-timing profiles from the paired utterances also failed to outperform fixed pace on the held-out actors. These acted sentences do not measure real Sales listening or interruption; the candidates were not integrated into Nancy.
- A semantic Sales head improved the earlier intent-only regression from 1/18 to 9/18 on 27 examples, but still made two critical routing errors. Expanding to 52 original role-plays scored 7/18, so neither variant was adopted. The reused evaluation is a regression set, not a fresh blind release test.

## Evidence required to close Phase 2

1. Accept the versioned product fact set for the pilot. Score original Sales behavior and approved claims on fresh, distinct cases; reject a candidate with invented rates, features, follow-ups or bookings. Keep factual retrieval separate from behavioral fitting.
2. Record or provide separately approved, real performance takes from a consented performer. Motion may be trained separately from Nancy's existing likeness and voice; don't copy the performer’s likeness or voice without that permission. Required beats: listening, brief greeting, discovery, calm objection handling, interruption to listening, and refusal. Keep any hand/torso movement natural without making separate full-body training a Phase 2 requirement.
3. Keep consent by clip and keep views from the same take in the same split. Fit the gesture/speaking behavior only from the permitted inputs; reject a run that has no eligible holdout. Review a short **offline** render showing natural expression and speech delivery before marking the result ready for Phase 3.

### Fast-path local Sales rehearsal update
- Two new conversation-level cases pass: (1) a price objection after a meeting is accepted still gets a direct, unquoted price response; (2) declining the meeting and asking about discounts in one turn acknowledges both, and a later product question is still answered with its source.
- All 13 offline rehearsal tests in this branch pass. These are deterministic behavior changes, not a promoted learned model.
