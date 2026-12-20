/-!
Formal counterpart to agency/states.py.

`Step` lists exactly the allowed transitions. scripts/check_parity.py compares
these constructors with `ALLOWED` in states.py and fails if they differ.

What this proves: facts about which transitions exist (I1-I6 at the edge level).
What it does not prove: single-use authorizations, effect-evidence kinds, named
humans, budgets or hashing. Those are Python-only guards and are tested there.
-/

namespace Agency

inductive State where
  | proposed | humanGate | authorized | dispatched
  | effectVerified | uncertain | repair | completed | rejected
  deriving DecidableEq, Repr

inductive Step : State → State → Prop where
  -- proposal is handed to a human gate
  | submit : Step .proposed .humanGate
  -- a named human authorizes
  | approve : Step .humanGate .authorized
  -- a named human rejects
  | reject : Step .humanGate .rejected
  -- authorized work is dispatched
  | dispatch : Step .authorized .dispatched
  -- an independent check confirms the external effect
  | verify : Step .dispatched .effectVerified
  -- the effect cannot be confirmed
  | doubt : Step .dispatched .uncertain
  -- only verified work completes
  | complete : Step .effectVerified .completed
  -- uncertainty goes to repair
  | investigate : Step .uncertain .repair
  -- repair resumes by dispatching again (the Python side needs fresh authorization)
  | resume : Step .repair .dispatched

inductive Reachable : State → Prop where
  | start : Reachable .proposed
  | step {a b : State} : Reachable a → Step a b → Reachable b

-- I1: authorization is not execution
theorem human_gate_cannot_dispatch : ¬ Step .humanGate .dispatched := by
  intro h
  cases h

-- I2: a model proposal is not authority; it must pass the human gate
theorem model_proposal_is_not_authority : ¬ Step .proposed .authorized := by
  intro h
  cases h

theorem authorized_only_from_human_gate {s : State}
    (h : Step s .authorized) : s = .humanGate := by
  cases h
  rfl

-- I3: a receipt is not effect verification
theorem receipt_is_not_effect_verification : ¬ Step .dispatched .completed := by
  intro h
  cases h

theorem verified_only_from_dispatched {s : State}
    (h : Step s .effectVerified) : s = .dispatched := by
  cases h
  rfl

-- I4: unknown effect is not completion
theorem effect_unknown_is_not_completed : ¬ Step .uncertain .completed := by
  intro h
  cases h

-- I5: only verified work enters completed
theorem only_verified_enters_completed {s : State}
    (h : Step s .completed) : s = .effectVerified := by
  cases h
  rfl

-- I6 (edge level): dispatch comes only from authorized or repair
theorem dispatch_only_from_authorized_or_repair {s : State}
    (h : Step s .dispatched) : s = .authorized ∨ s = .repair := by
  cases h with
  | dispatch => exact Or.inl rfl
  | resume => exact Or.inr rfl

theorem completed_is_terminal {s : State} : ¬ Step .completed s := by
  intro h
  cases h

-- Reachability: nothing completes without having been verified first
theorem completed_reachable_only_via_verified
    (h : Reachable .completed) : Reachable .effectVerified := by
  cases h with
  | step hr hs =>
    have e := only_verified_enters_completed hs
    exact e ▸ hr

end Agency

#print axioms Agency.completed_reachable_only_via_verified
