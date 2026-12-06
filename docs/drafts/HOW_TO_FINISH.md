# How to finish the design report and README

Same list as the note at the top of `docs/labtrail_solution_design_report_a2_updated.md`. The README does not carry this index at the top. Search `TODO-STUDENT` in both files.

Do not paste `design_report_evidence_pack.md`, `readme_additions_outline.md`, or `prototype_section_outline.md` into the report or the README. The outline’s older figures (237 tests, photos at 44%, second OCR pass as future work) are not current.

Only you can do: the stakeholder interview, the demo video, the presentation, confirming the deadline and the rubric, choosing which file becomes the PDF, and writing every **YOUR WORDS NEEDED** block.

The checklist with links is [STUDENT_TODO.md](STUDENT_TODO.md).

| # | File | Section | Line | What you write |
| ---: | :--- | :--- | ---: | :--- |
| 1 | Design report | LabTrail | 70 | Confirm the course code, the deadline, and the rubric on the copy you will submit, and write one sentence on what this revision is. |
| 2 | Design report | 1.1 The Business Problem | 82 | Why this problem matters, in your own words, including who has it and how you know. |
| 3 | Design report | 1.2 Proposed Solution Direction | 94 | Revise the paragraph below. It still describes the hosted design as the product. Do not delete your wording until you have replaced it; the facts to correct are listed here. |
| 4 | Design report | 1.3 Architectural Positioning & Capability Boundary | 106 | The originality argument: what kind of “agent” this is, what it is forbidden to do, and what you kept from the Document Intelligence pattern without its generative boxes. |
| 5 | Design report | 2.1 Discovery Basis & Operating Context | 120 | Stakeholder story and interview findings. Only you can say who you spoke to, what they do today, and what you changed because of it. |
| 6 | Design report | 2.2 Current Workflow Reference Model | 135 | Where the prototype picks up the workflow in Figure 1, and what is still true after a patient uses it. |
| 7 | Design report | 2.3 Capability Boundary | 209 | What is inside the prototype, and what you are still refusing, in your own words. |
| 8 | Design report | 2.4 Stakeholders & Authority Boundaries | 219 | Who can actually do something in the demo, and which rows are design roles rather than people you have worked with. |
| 9 | Design report | 3.1 Functional Requirements (`FR-01` – `FR-24`) | 244 | For each Partial row, what a grader can see, and what is still only specified. Also the FR-22 tradeoff, in your own words: why sending the code with the link was acceptable, and what risk you accepted on purpose. |
| 10 | Design report | 3.2 Non-Functional Requirements (`NFR-01` – `NFR-20`) | 309 | Which numbers were measured, and which are still targets. |
| 11 | Design report | 3.3 Architectural Constraints (`C-01` – `C-08`) | 326 | Which constraints the demo keeps, and which it only illustrates. |
| 12 | Design report | 3.4 Representative Scenarios (`SC-01` – `SC-05`) | 340 | Which scenario you will run in the demo, and with which file. |
| 13 | Design report | 3.5 AI-Assisted Operating Context | 356 | If you want this stage table in your own wording, rewrite the actor column. Do not put a generative classify stage back unless you build one. |
| 14 | Design report | 4. Domain Model & Core Entities | 370 | Which classes exist on screen, and which are only in the model. |
| 15 | Design report | 5.0 Running prototype versus this design | 575 | Add your own column, or a paragraph, for why you accepted each gap. Which rows are a deliberate prototype cut, and which sentences in this report are now wrong. |
| 16 | Design report | 5.1 Four-Zone Trust Architecture | 643 | Whether Figure 3 stays as the planned deployment, and what you want a grader to compare to the app. |
| 17 | Design report | 6.3 Risk Register (`R-01` – `R-10`) | 714 | Which open questions are resolved in the design, and which are resolved in the demo. Compare the on-screen consent with Section 7.5.6 before you call them the same text. |
| 18 | Design report | 7.1 Component Interactions & End-to-End Data Flows | 733 | One paragraph that is the path you can run, and one that is still the design. |
| 19 | Design report | 7.2 Interface Contracts (`IF-01` – `IF-05`) | 749 | Which of IF-01–IF-05 are real function calls, and which are still a future HTTP API. |
| 20 | Design report | 7.4.2 Comprehensive Exception Handling Matrix (35 Cases) | 973 | Which exception rows you implemented, and which are still the hosted design. |
| 21 | Design report | 7.5.4 Trust Boundary & URI Fragment Qualifications | 1031 | What you implemented from §7.5, and what is still the paper protocol. The FR-22 tradeoff (one inbox holds both secrets) needs your own sentences. The convenience sentence that was already in this section is not a substitute for that. |
| 22 | Design report | 7.6.1 Candidate & Report Review Queue State Machine | 1094 | How confirming many rows stays an explicit patient action. |
| 23 | Design report | 7.7 Sequence Interaction Model | 1182 | What you will change on Figure 7 so it matches the link you copy during the demo. |
| 24 | Design report | 7.8 Design Decision Records (`DR-01` – `DR-05`) | 1207 | Design-rationale reflections. What you decided when the paper said to use a model in Z4, and why sending the code with the link was acceptable. |
| 25 | Design report | 8.1 Seven-Increment Implementation Plan (`Increments 0` – `6`) | 1231 | What slice you built, and which increment exit tests you did not run. |
| 26 | Design report | 8.2 AI-Assisted Development Boundaries & Verification Gates | 1259 | How you used AI tools, what you personally checked, and what you rejected or narrowed. Lessons learned belong here, not in a generated restatement of the table. |
| 27 | Design report | 8.3.4 Prototype modules (running code) | 1348 | How a reader gets from a requirement id to a file, if you want that sentence in your own words. The table is the fact list. |
| 28 | Design report | Part E — Prototype facts (`CL-42`) | 1413 | The one sentence you want a grader to remember about sending the code with the link, in your own words. CL-41 already states the tradeoff. Rewrite it if that sentence is not yours. |
| 29 | Design report | B.1 Record of AI Assistance | 1427 | Add rows only for help you can personally describe. The right-hand column has to be your verification. Do not paste a restatement of the pull request. |
| 30 | Design report | B.2 Status, measured results, and open limits | 1531 | Conclusion, in your own words: what is done, what missed its number, what you will not build for this course, and what you learned. |
| 31 | README.md | Demo path for graders | 384 | Which path you will show live, and what the grader should notice when something is wrong. Confirm the embedded video still matches this UI. |
| 32 | README.md | Where to see the AI features | 652 | Why RAG and fine-tuning were left out, in your own words. The table only says they are not in the build. |
| 33 | README.md | AI-assisted development record | 680 | How you used coding agents, what you checked before merging, and what you rejected or narrowed. |
| 34 | README.md | Roadmap | 735 | What you would build next, and what must stay true if you add it. The list above is the unchecked roadmap plus one fax idea that is not in the code. |
| 35 | README.md | Limitations | 788 | What a grader should not trust this prototype to do, in your own words, including any limit from your own trials that is not in these files. |

