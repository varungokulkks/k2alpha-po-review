# Process flow

How a purchase order (PO) moves through the review app, from arrival to approval. The diagrams are written in Mermaid, so GitHub draws them directly from this file.

**Terms used below**

| Term | Meaning |
|---|---|
| Quote | The approved price agreement: quote **Q-A100-01**, SKU **A100**, quantity **10**, **₹1,300** per unit |
| Delivery | One version of a PO arriving, either as a digital order or as a scanned document read by OCR |
| Version | A buyer's correction arrives as a new version number of the same PO, for example PO-009 v1 → v2 |
| Queue rule | The auto-clear rule in use: **R2, exact match, digital only** |
| Confidence | How sure the OCR is about the scanned unit price. Below **0.8** counts as low |

---

## 1. End-to-end review flow

The operator's path through one PO.

```mermaid
flowchart TD
    A(["PO delivery arrives"]) --> B["Queue keeps one record per PO id<br/>current version = highest version received"]
    B --> C["Operator opens the PO"]
    C --> D["Compare with approved quote<br/>SKU · quantity · unit price"]
    D --> E{"Queue rule R2<br/>exact match AND digital order?"}

    E -- Yes --> F["Eligible for auto-clear"]
    E -- No --> G["Needs review<br/>with concrete reasons"]

    G --> H{"Operator wants<br/>a follow-up note?"}
    H -- Yes --> I["Draft follow-up with the LLM<br/>(editable note)"]
    H -- No --> J
    I --> J{"Approve the version on screen"}
    F --> J

    J --> K{"Is that version<br/>still current?"}
    K -- Yes --> L(["Approved"])
    K -- "No, a correction arrived" --> M["Approval blocked<br/>show field changes and<br/>recommendation before → after"]
    M --> N["Operator opens the new version"]
    N --> D

    classDef good fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef warn fill:#fef3c7,stroke:#d97706,color:#78350f
    classDef bad fill:#fee2e2,stroke:#dc2626,color:#7f1d1d
    classDef llm fill:#ede9fe,stroke:#7c3aed,color:#3b0764
    class F,L good
    class G warn
    class M bad
    class I llm
```

---

## 2. Clearance decision (rule R2)

Every PO is checked against all four conditions, and every failed check adds a reason in plain words, for example *"Unit price ₹1,350 is ₹50 (3.8%) above the quoted ₹1,300."* A PO with no reasons is eligible for auto-clear.

```mermaid
flowchart LR
    P(["PO version"]) --> S{"SKU = A100?"}
    P --> Q{"Quantity = 10?"}
    P --> U{"Unit price = ₹1,300?"}
    P --> D{"Digital order?"}

    S -- No --> R1["SKU is not the quoted SKU"]
    Q -- No --> R2["Quantity differs from the quoted 10"]
    U -- No --> R3["Price is above or below the quote"]
    D -- "No, scanned" --> R4["Scans always get a human check"]

    R1 & R2 & R3 & R4 --> L["Reasons list<br/>(a passed check adds nothing)"]

    L --> E{"Any reasons?"}
    E -- No --> OK(["Eligible for auto-clear"])
    E -- Yes --> REV(["Needs review<br/>shows every reason"])

    classDef good fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef warn fill:#fef3c7,stroke:#d97706,color:#78350f
    classDef reason fill:#fff7ed,stroke:#fdba74,color:#7c2d12
    class OK good
    class REV warn
    class R1,R2,R3,R4 reason
```

Why scans always go to review: in the verified data, PO-006 was a scan read as ₹1,300 at **0.98** confidence when the real price was ₹1,800, so even high confidence is not safe enough to auto-clear. Low-confidence scans (below 0.8) are also flagged so the operator checks the original document first.

| | R1: exact match | R2: exact match, digital only (in use) |
|---|---|---|
| Auto-clears / total | 4/8 (50%) | 1/8 (12.5%) |
| Incorrect clears / auto-clears | 1/4 (25%) | 0/1 (0%) |

---

## 3. A correction arrives mid-review (PO-009)

The buyer sends v2 (quantity 12) while the operator is still looking at v1. The approval names the version on screen, so it cannot silently approve terms that have changed.

```mermaid
sequenceDiagram
    autonumber
    actor Op as Operator
    participant UI as Review screen
    participant API as Python API
    participant Q as Queue (rebuilt per request)

    Op->>UI: Open PO-009
    UI->>API: actions [open PO-009]
    API->>Q: replay actions over fixtures
    Q-->>UI: PO-009 v1 · Eligible for auto-clear

    Note over Op,Q: Buyer's correction arrives while v1 is on screen
    Op->>UI: Deliver v2 (quantity 12)
    UI->>API: actions [... , deliver v2]
    API->>Q: v2 > v1, so v2 becomes current
    Q-->>UI: queue shows v2 · screen stays on v1

    Op->>UI: Approve v1
    UI->>API: actions [... , approve PO-009 v1]
    API->>Q: is v1 still current? No
    API-->>UI: Approval blocked · Quantity 10 → 12 ·<br/>Eligible → Needs review
    Op->>UI: Open v2 and review again

    Note over Op,Q: The old v1 delivery is replayed
    Op->>UI: Replay v1 delivery
    UI->>API: actions [... , deliver v1]
    API->>Q: v1 already received, so ignore it
    Q-->>UI: still one PO-009, at v2 · log: "Replay ignored"
```

**Delivery rules**

| What arrives | Result |
|---|---|
| A higher version | Becomes current. If the PO was already approved, it is reopened for review |
| The same version again, same content | Logged as a replay and ignored |
| The same version again, different content | Rejected as a conflict, because a change needs a new version number |
| An older version arriving late | Kept in history, never becomes current |

---

## 4. Draft follow-up with the LLM

Only for POs that need review. The LLM writes a suggestion for the operator; it never decides anything. All checks and decisions are plain Python rules.

```mermaid
sequenceDiagram
    autonumber
    actor Op as Operator
    participant UI as Review screen
    participant API as Python API
    participant P as prompts/ files
    participant G as Gemini (free tier)

    Op->>UI: Draft follow-up on PO-008 v1
    UI->>API: POST /api/draft-followup<br/>{actions, poId, version}
    API->>API: rate limit: 12 per minute per IP
    API->>API: rebuild queue · version still current?
    alt version is stale
        API-->>UI: 409 Draft blocked, shows what changed
    else PO is eligible for auto-clear
        API-->>UI: 422 No follow-up needed
    else needs review
        API->>P: system instruction + per-PO template
        API->>G: PO fields, quote, mismatches,<br/>scan confidence (key in header)
        alt Gemini answers within 15 s
            G-->>API: draft text
            API-->>UI: {draft, model}
            UI-->>Op: editable note · "Drafted by gemini-…"
        else timeout, rate limit, no key or error
            API-->>UI: {error, code}
            UI-->>Op: "Draft unavailable" · review and approval still work
        end
    end
```

What the note contains, as the prompt requires:

1. One sentence on why the PO needs review.
2. **Check:** one to three items to verify.
3. **Next step:** usually contact the buyer to confirm the change or ask for a corrected PO.

For a low-confidence scan, the first check is always the original scanned document, before contacting the buyer, because the mismatch may be an OCR error rather than the buyer's.

---

See [ARCHITECTURE.md](ARCHITECTURE.md) for the technical design and [LOCAL_SETUP.md](LOCAL_SETUP.md) to run it yourself.
