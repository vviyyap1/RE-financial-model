# RE Financial Model

A local web app where a real estate analyst works on deals with an agent. The agent runs on the
[Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview).

**Setting it up on your own Mac?** Follow [SETUP.md](SETUP.md). [Setup](SETUP.md#setup) covers installing, your Claude
API key, the Excel add-in and fixing problems. [Test case study](SETUP.md#test-case-study) then takes one apartment deal
from the offering memo to a revised model. The rest of this page is for people who work on the code.

## Run it

You need [uv](https://docs.astral.sh/uv/) and Node 22.12 or later.

```sh
./dev.sh          # development, with live reload: http://localhost:5173
```

Or build the interface once and run a single server on http://localhost:8010:

```sh
(cd web && npm install && npm run build)
uv run python main.py
```

Run these from the main folder, the one with `main.py`. npm only works inside `web/`, and the brackets take care of that.

Run the tests with `uv run pytest`.

## Excel add-in

The add-in puts a **Deal chat** button in Excel. It links the open workbook to one chat, and that chat's agent then
reads, calculates and fills cells in the workbook while you watch. To add it to Excel on this Mac:

```sh
./excel-addin/install.sh            # add --remove to take it out
```

It asks for your Mac password once, to trust a certificate for `localhost`: Excel only loads add-ins over HTTPS.
Each computer makes its own certificate and key, in `data/certs/`. Never share them.
Restart the app and Excel afterwards. The app has to be running while you use the add-in.

- **Connecting.** The panel shows a code, such as `KQTM-RW`. Type it into the deal's chat in the browser, under **Connect
  Excel**. Until then the panel can't read the chat or exchange cells. The connection lasts until the app stops, the chat is
  deleted or you disconnect it. A workbook saved under another name needs a code of its own. A chat works with one open
  workbook at a time.
- **From the chat to Excel.** Messages sent in the panel or in the browser both reach the workbook. Changes go in without
  asking, and Undo in Excel takes them back. The agent can't put a fixed value over a formula unless it says so explicitly.
- **From Excel to the chat.** With each message the agent is told which cells you have selected and which you changed.
  It sees changes only while the panel is open.

## Sign-in

**Use your own Anthropic API key.** Copy `.env.example` to `.env`, and set `AGENT_AUTH=api_key` and `ANTHROPIC_API_KEY`.
Usage is billed to that key's account. [SETUP.md](SETUP.md#3-connect-it-to-claude) has the steps.

Without a `.env` file, the app uses the Claude account signed in on the computer, and draws from that plan's limits. That
is there for the developer's own local use. Anthropic
[doesn't allow](https://code.claude.com/docs/en/legal-and-compliance#authentication-and-credential-use) an app
to route other people's requests through a Claude plan.

The app has no user accounts, so it only accepts connections from the computer it runs on.

## How it fits together

| Path | What it does |
|---|---|
| `server/app.py` | HTTP API, and serves the built interface |
| `server/agent.py` | Runs the agent, streams replies, and asks for approvals |
| `server/skills.py` | Reads and writes skills, and checks the ones you upload |
| `server/excel.py` | Links open workbooks to chats, and gives the agent its Excel tools |
| `server/pairing.py` | The codes that connect a workbook to a chat, and what a connected panel may do |
| `server/https.py` | The HTTPS address that Excel loads the add-in from, on port 8011 |
| `server/store.py` | Chats and messages, in SQLite |
| `server/workspace.py` | Each chat's folder and files |
| `server/layout.py` | Moves files of older chats into `input/`, `output/` and `work/` |
| `web/src/` | React interface |
| `web/src/excel/` | The add-in's panel, and what it does in the workbook |
| `excel-addin/` | The add-in's manifest and installer |
| `skills/skills/<name>/SKILL.md` | Skills you wrote or uploaded, with their other files |
| `excel-model/` | Blank Excel models. Each new chat gets its own copy. `case-studies/` has the test case study's files. Git only tracks the ones listed in `.gitignore` |
| `data/` | Chats and deal files. Not in git |

Everything the app stores is in `data/`:

```
data/
  app.db                 chats, messages and settings
  workspaces/<chat id>/  one folder per chat, shown in the panel beside it
    input/               files you attach, and a copy of each Excel model
    output/              finished files the agent makes
    work/                the agent's scripts and scratch files
  backups/<date>/        a copy of the chats and files, made before older chats were moved into these folders
  certs/                 the certificate for the Excel add-in
```

Deleting a chat deletes its folder, but not copies of it in `backups/`.

## Uploading a skill

On the Skills page, choose **Upload skill** or drop a `.skill` or `.zip` file there. It needs a `SKILL.md` with a
description, at the top level or inside one folder. Then turn it on in a chat from the **Skills** menu.

- Uploading only unpacks the file. Nothing in it runs. The limits are 500 files and 100 MB.
- A skill can contain scripts and instructions that the agent follows, so only add ones from people you trust.
- Settings that would let a skill run things or skip your approval, such as `allowed-tools` and `hooks`, are removed.
  The page tells you when that happens.

## What the agent can do

- It reads and changes files in the chat's own folder, and searches the web, without asking. It is told to leave
  `input/` as it is and save finished files in `output/`.
- It reads and changes a workbook you linked from Excel, without asking.
- It reads the files of a skill that is on in the chat without asking. Changing them asks.
- Simple file commands inside that folder, such as copying or making a folder, count as file changes and don't ask.
- It asks before it runs any other command, opens a web page, or uses any other file outside that folder.
- The **Auto-allow** switch in the message box turns that asking off for every chat, until you switch it off again.
  It is off to start with, and the app remembers it after a restart.
- An approved or auto-allowed command runs with your account's access to this computer. There is no sandbox yet.
- It doesn't load your personal Claude Code settings, skills or connectors.

## Credits

`skills/skills/value-add-apartment-acquisition-model-v0967/` is the operator skill for the Value-Add Apartment Acquisition
Model, with a copy of the model. The same model is in `excel-model/`. All of these are by
[Adventures in CRE](https://www.adventuresincre.com/) (A.CRE), and the model's author is Spencer Burton. Copyright (c) Adventures in CRE, LLC. All rights reserved. They are shared here free of charge
under [A.CRE's own licence](skills/skills/value-add-apartment-acquisition-model-v0967/LICENSE.txt), which you must follow
if you use or share them. Among other things, you may not charge for them, and you must keep that licence, the credits
and the model's Version tab.

The [test case study](SETUP.md#test-case-study) uses these documents:

| Document | Produced by | In this repository |
|---|---|---|
| "Multifamily Offering Memorandum, 849 North Bunker Hill Avenue, Los Angeles, CA 90012", 2024 | Colliers International Greater Los Angeles, Inc., Ghobadi Multifamily Investment Team | No. [PDF on the team's website](https://static1.squarespace.com/static/5c8be72a7a1fbd4abba91ff8/t/66b2612ae5f82336cd1490f4/1722966317772/849+N+Bunker+Hill+OM.pdf) |
| "Figures, Los Angeles Multifamily, Q3 2026" | CBRE Research, CBRE, Inc. It names CBRE Econometric Advisors, MSCI Real Capital Analytics and Oxford Economics as its sources | No. [CBRE's page](https://www.cbre.com/insights/figures/los-angeles-multifamily-figures-q3-2026) |
| `rent-comps.xlsx` and `sales-comps.xlsx` | The author of this project, from public listings on Apartments.com and Zillow. They may be out of date or incomplete, and are only for the example | Yes, in `excel-model/case-studies/849Nbunkerhill/` |

Each document belongs to its owner. Naming them here gives no permission to copy them.

This project isn't affiliated with or endorsed by Adventures in CRE, Colliers, CBRE, Apartments.com or Zillow.
