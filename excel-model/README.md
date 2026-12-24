# Excel models

Each new chat gets its own copy of every `.xlsx` and `.xlsm` file in this folder, in the chat's `input/` folder. The agent
never changes the originals. Chats you already have don't get models you add later.

| Model | Made by |
|---|---|
| `Value-Add-Apartment-Acquisition-Model_v0.967.xlsm` | [Adventures in CRE](https://www.adventuresincre.com/a-cre-value-add-apartment-acquisition-model/) (A.CRE), by Spencer Burton. Free to use and share under [A.CRE's licence](../skills/skills/value-add-apartment-acquisition-model-v0967/LICENSE.txt). You may not charge for it, and you must keep the credits, the licence and the Version tab |

Copyright (c) Adventures in CRE, LLC. All rights reserved. The model comes filled in with A.CRE's example deal.

**Adding your own model.** Copy it into this folder. The app only looks here, not in subfolders.

**What git shares.** Git tracks the workbooks directly in this folder, so only put blank models here. Don't put a model with
a real deal in it, or one you aren't allowed to share.

**Case study.** `case-studies/849Nbunkerhill/` has the rent comps and sales comps for the
[test case study](../SETUP.md#test-case-study). The offering memorandum and the market report aren't included, because they
belong to their publishers. [Stage 1](../SETUP.md#stage-1-collect-the-files) says where to download them.

Git ignores everything else in `case-studies/`. To share another file there, check that you're allowed to, then add a line
for it in `.gitignore`.
