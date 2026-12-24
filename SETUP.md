# Set up and test RE Financial Model

This guide has two sections:

1. [Setup](#setup): install the app and the Excel add-in on your Mac.
2. [Test case study](#test-case-study): take one apartment deal from an offering memorandum to a revised model.

## Setup

This guide is for one person running the app on their own Mac. You need to be comfortable pasting commands into
Terminal. Nothing here needs programming.

1. [What you need](#1-what-you-need)
2. [Get the app](#2-get-the-app)
3. [Connect it to Claude](#3-connect-it-to-claude)
4. [Start it](#4-start-it)
5. [Add your Excel model and skills](#5-add-your-excel-model-and-skills)
6. [Add the Excel add-in](#6-add-the-excel-add-in)
7. [Stay safe](#7-stay-safe)
8. [Update, back up and remove](#8-update-back-up-and-remove)
9. [Fix problems](#9-fix-problems)
10. [What hasn't been tested](#10-what-hasnt-been-tested)

### 1. What you need

| | Version | Check it with |
|---|---|---|
| A Mac | Tested on macOS 15 with Apple silicon | Apple menu > About This Mac |
| git | Any recent version | `git --version` |
| [uv](https://docs.astral.sh/uv/), which installs Python for you | Tested with 0.9 | `uv --version` |
| [Node.js](https://nodejs.org/) | 22.12 or later | `node --version` |
| Excel for Mac, only for the add-in | A current Microsoft 365 version. Tested with 16.118 | Excel > About Excel |

If you use [Homebrew](https://brew.sh/), this installs the first three:

```sh
brew install git uv node
```

### 2. Get the app

On this project's GitHub page, choose **Code** and copy the HTTPS address. Put it in place of `<repository address>`:

```sh
git clone <repository address> RE-financial-model
cd RE-financial-model
```

This is the **main folder**, the one with `main.py` in it. Run every command in this guide from here. In a new Terminal
window, go back to it with `cd` first, such as `cd ~/Documents/RE-financial-model`. Run `ls main.py` to check that you are in the
right place.

Then install what the app needs and build its pages:

```sh
uv sync
(cd web && npm ci && npm run build)
```

`uv sync` also downloads Python 3.12 if your Mac doesn't have it.

**uv and npm do different jobs.** uv runs the app, which is written in Python. npm builds the pages you see in the browser and
in Excel, and its files are in the `web` folder. The brackets in the second command run npm inside `web`, then bring you back to the
main folder. You only need npm again after an update.

### 3. Connect it to Claude

**Use your own API key.** Make one in the [Claude Console](https://platform.claude.com/). Usage is billed to that
account. Then create your settings file and open it:

```sh
cp .env.example .env
chmod 600 .env
open -e .env
```

Change the `AGENT_AUTH` line, and replace the `# ANTHROPIC_API_KEY=` line, so they read:

```
AGENT_AUTH=api_key
ANTHROPIC_API_KEY=your key
```

Never share your key, paste it into a chat, or commit it. Git ignores `.env`.

**What about a Claude plan?** `AGENT_AUTH=plan` uses the Claude account signed in on the computer. It is there for the
developer's own local use. Anthropic
[says](https://code.claude.com/docs/en/legal-and-compliance#authentication-and-credential-use) that apps built on the
Agent SDK should use API keys, and doesn't allow an app to send other people's requests through a Claude plan.

### 4. Start it

```sh
uv run python main.py
```

Open <http://localhost:8010>. Leave the Terminal window open while you use the app. To stop it, press Ctrl+C there.

To check that it works, choose **New**, type "What can you help me with?" and send it.

### 5. Add your Excel model and skills

**Model.** The A.CRE Value-Add Apartment Acquisition Model comes with the app, in `excel-model/`, and each new chat gets its
own copy. To use another model, copy the blank `.xlsx` or `.xlsm` file into that folder. Git tracks workbooks there, so don't
add one that holds a real deal or that you can't share. See [excel-model/README.md](excel-model/README.md).

**Skills.** A skill teaches the agent how to do a task. On the **Skills** page choose **Upload skill**, or drop a
`.skill` or `.zip` file there. Then turn it on in a chat from the **Skills** menu under the message box.

Two skills come with the app: one that reviews a deal's assumptions, and one by [Adventures in CRE](https://www.adventuresincre.com/)
for their Value-Add Apartment Acquisition Model. The second includes a copy of the model, and has
[its own licence](skills/skills/value-add-apartment-acquisition-model-v0967/LICENSE.txt).

Skills are saved in `skills/`, which git does track. If you add one that shouldn't be shared, don't commit it.

### 6. Add the Excel add-in

The add-in puts a **Deal chat** button on Excel's Home tab. It opens the chat for a deal beside the workbook, and the
agent there can read and change the workbook.

How it works: the app on your Mac also serves the add-in's panel, at `https://localhost:8011`. Excel only loads add-ins
over HTTPS, so your Mac has to trust a certificate for `localhost`.

**Everyone makes their own certificate.** A certificate only works with its private key. If people shared one, anyone
holding that key could pose as `localhost` on every Mac that trusts it. The steps below make a new pair on your Mac, in
`data/certs/`, which git ignores. Never send those files to anyone or copy them from someone else.

#### The quick way

Open Excel once, so that its folders exist. Then:

```sh
./excel-addin/install.sh
```

It builds the panel, makes your certificate, and adds the add-in to Excel. macOS asks for your password, to trust the
certificate. Then go to [Turn it on](#turn-it-on).

#### Step by step

This does the same as the script. Use it if you want to see each step, or if the script fails.

1. **Make the certificate's folder.** Only your account can open it.

   ```sh
   mkdir -p data/certs && chmod 700 data/certs
   ```

2. **Describe the certificate.** It covers only this computer, and can't be used to sign other certificates.

   ```sh
   cat > data/certs/openssl.cnf <<'CONF'
   [req]
   distinguished_name = name
   x509_extensions = ext
   prompt = no
   [name]
   CN = RE Financial Model (localhost)
   [ext]
   subjectAltName = DNS:localhost,IP:127.0.0.1
   basicConstraints = critical,CA:FALSE
   keyUsage = critical,digitalSignature,keyEncipherment
   extendedKeyUsage = serverAuth
   CONF
   ```

3. **Make the certificate and its key.** They last 800 days.

   ```sh
   (umask 077 && openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 800 -config data/certs/openssl.cnf -keyout data/certs/localhost.key -out data/certs/localhost.crt)
   ```

4. **Trust it for your account.** macOS asks for your password.

   ```sh
   security add-trusted-cert -p ssl -r trustRoot -k ~/Library/Keychains/login.keychain-db data/certs/localhost.crt
   ```

   To check, run this. It should end with "certificate verification successful".

   ```sh
   security verify-cert -c data/certs/localhost.crt -p ssl -s localhost
   ```

5. **Tell Excel about the add-in.** This copies one small file into the folder where Excel looks for add-ins.

   ```sh
   mkdir -p ~/Library/Containers/com.microsoft.Excel/Data/Documents/wef
   cp excel-addin/manifest.xml ~/Library/Containers/com.microsoft.Excel/Data/Documents/wef/re-financial-model.xml
   ```

#### Turn it on

1. Restart the app: press Ctrl+C where it runs, then `uv run python main.py`. It should print
   `Excel add-in ready on https://localhost:8011`.
2. Open <https://localhost:8011/excel.html> in Safari. It should load without a certificate warning, and tell you to
   open the page from Excel.
3. Save your work, quit Excel with Cmd+Q, and open your deal's workbook.
4. On the **Home** tab choose **Deal chat**. If it isn't there, look in **Home > Add-ins > RE Financial Model**.
5. The panel shows a code, such as `KQTM-RW`. In the browser, open the deal's chat, choose **Connect Excel** at the top, and
   type the code. For a deal without a chat, use **Connect a workbook that is open in Excel** on the **New** page.
6. Ask "What is the going-in cap rate in this workbook?" to check that the agent can read it.

**When you need a new code.** A connection lasts until you stop or restart the app, delete the chat, disconnect it, connect
another workbook to the chat, or save the workbook under another name. Closing the panel doesn't end it. Each code works
once, for one chat, within 5 minutes. Then the panel shows a new one. Save the workbook after you connect, so that the right
chat offers to connect it next time.

The app has to be running while you use the add-in. The agent changes a linked workbook without asking. To take a change
back, use Undo in Excel.

### 7. Stay safe

- **One person, one computer.** The app has no user accounts and only answers this Mac. Don't put it on a server or
  share its port.
- **Only type a code that you see in your own Excel.** It lets that workbook's panel read the chat, send messages and approve
  the agent's requests. The code connects a workbook. It isn't a sign-in for people.
- **Commands run as you.** An approved command can do anything your Mac account can. Read a request before you allow it.
- **Auto-allow** stops the agent from asking, in every chat, until you switch it off. It stays on after a restart. Leave
  it off unless you are watching.
- **Skills** can contain scripts and instructions that the agent follows. Only add ones from people you trust.
- **Your deal files** stay on your Mac, but what the agent reads is sent to Anthropic. Check that your firm allows that.
- **Check the numbers** before you use them in a decision.

### 8. Update, back up and remove

**Update.** Stop the app with Ctrl+C, then:

```sh
git pull
uv sync
(cd web && npm ci && npm run build)
uv run python main.py
```

Reload the browser page. If the update changed the add-in, also run `./excel-addin/install.sh` again and restart Excel.

**Back up.** Stop the app, then copy these somewhere safe:

- `data/`: chats, attached files and the agent's work. It also holds your certificate's key, in `data/certs/`. Leave that
  folder out if the copy goes anywhere shared.
- `excel-model/` and `skills/`: your models and skills.

Deleting a chat in the app deletes its files too.

**Remove the add-in.**

1. Run `./excel-addin/install.sh --remove`. It takes the add-in out of Excel, stops your Mac trusting the certificate, and
   deletes the certificate files.
2. Open **Keychain Access**, search the **login** keychain for "RE Financial Model (localhost)", and delete it if it is
   still listed.
3. Quit and reopen Excel, and restart the app.

**Remove the app.** Remove the add-in first. Back up anything you want to keep, then delete the `RE-financial-model`
folder.

### 9. Fix problems

| What you see | What to do |
|---|---|
| "address already in use" for port 8010 | The app may already be running in another window. If something else uses the port, start it on another one: `PORT=8020 uv run python main.py`, and open <http://localhost:8020> |
| "The Excel add-in is off: port 8011 isn't free" | Stop the other program or the other copy of the app. The add-in can't use a different port |
| "AGENT_AUTH=api_key needs ANTHROPIC_API_KEY to be set" | Check both lines in `.env`. The key's line must not start with `#` |
| The page says you aren't signed in to Claude | The app is using `AGENT_AUTH=plan`. Set up your API key as in step 3 |
| "The web interface is not built yet" | Run `(cd web && npm ci && npm run build)`, then restart the app |
| After an update, a button is grey or gives an error such as "Method Not Allowed" | The old app is still running. Stop it, start it again, and reload the page |
| A certificate warning, or an empty or failed panel in Excel | Check that the app is running, then open <https://localhost:8011/excel.html> in Safari. If Safari warns you, run `./excel-addin/install.sh` again |
| "That code isn't right, or it has expired" | Type the code that Excel shows now. After five wrong codes, every waiting code is replaced |
| The panel asks for a code again | The connection ended, usually because the app was restarted. Type the new code into the deal's chat |
| No **Deal chat** button | Quit Excel with Cmd+Q, not just the window, and open it again. Look in **Home > Add-ins**. If it still isn't there, run `./excel-addin/install.sh` again. Work Macs can block add-ins, so you may have to ask IT |
| "Open Excel once on this Mac" | Open Excel, close it, and run the script again |
| npm says it can't find `package.json`, a "build" script or a lockfile | npm ran outside the `web` folder. Go to the main folder and run `(cd web && npm ci && npm run build)`, with the brackets |
| "can't open file … main.py" | You aren't in the main folder. `cd` to it, then run `uv run python main.py` |
| `node` or `uv` isn't found | Install it as in step 1, then open a new Terminal window |

### 10. What hasn't been tested

- **Windows and Linux.** Not supported. The add-in's installer and **Show in Finder** only work on a Mac, and nobody has
  run the rest there.
- **Macs with an Intel processor**, and macOS versions other than 15.
- **Excel on the web, on iPad or on Windows**, and add-ins sent out by a company's Microsoft 365 administrator.
- **More than one person using the same copy of the app.** It isn't built for that.
- **Recalculating outside Excel.** The app can't recalculate a saved workbook by itself. Link it with the add-in, or open
  it in Excel and save it.

## Test case study

This walks through one deal from start to finish, using 849 N Bunker Hill in Los Angeles. You build a baseline from the
broker's offering memorandum (OM) alone, then revise it with comps and market data, and compare the two.

Any apartment deal works. If you use another property, change the name in the prompts and file names.

> **How far this has been tested.** All the prompts were run from start to finish with the
> real agent. From stage 3 on, a stand-in for Excel that calculates the real model took Excel's place, so these exact prompts
> haven't been tried in Excel itself. Shorter versions of the ones in stages 4, 5 and 7 have worked in Excel for Mac.

You'll go through these stages:

1. [Collect the files](#stage-1-collect-the-files)
2. [Start the chat](#stage-2-start-the-chat)
3. [Open the model in Excel](#stage-3-open-the-model-in-excel)
4. [Clear the example deal](#stage-4-clear-the-example-deal)
5. [Build the baseline from the OM](#stage-5-build-the-baseline-from-the-om)
6. [Keep a copy of the baseline](#stage-6-keep-a-copy-of-the-baseline)
7. [Revise it with comps and market data](#stage-7-revise-it-with-comps-and-market-data)
8. [Review the result](#stage-8-review-the-result)

Finish [Setup](#setup) first, including the Excel add-in. Then start the app from the main folder, and keep that Terminal
window open:

```sh
cd ~/Documents/RE-financial-model    # wherever your copy is
uv run python main.py
```

You work in two places: the browser, at <http://localhost:8010>, and Excel. In stage 3 you connect them with a code.

### Stage 1: Collect the files

The A.CRE Value-Add Apartment Acquisition Model comes with the app, in `excel-model/`. Every new chat gets a copy by itself.

The deal documents go in `excel-model/case-studies/849Nbunkerhill/`. The comps are already there. Download the other two
yourself, and save them in that folder:

| Document | Where to get it | Save as |
|---|---|---|
| Rent comps | Comes with the app | `rent-comps.xlsx` |
| Sales comps | Comes with the app | `sales-comps.xlsx` |
| Colliers, Multifamily Offering Memorandum, 849 North Bunker Hill Avenue, 2024 | [PDF from the Colliers team's website](https://static1.squarespace.com/static/5c8be72a7a1fbd4abba91ff8/t/66b2612ae5f82336cd1490f4/1722966317772/849+N+Bunker+Hill+OM.pdf) | `849+N+Bunker+Hill+OM.pdf` |
| CBRE, Los Angeles Multifamily Figures Q3 2026 | [CBRE's page](https://www.cbre.com/insights/figures/los-angeles-multifamily-figures-q3-2026), then **Download** | `Los_Angeles_Multifamily_Snapsh.pdf` |

- The OM and the market report aren't in this repository because they belong to their publishers, and their terms apply.
  Download a copy for your own use, and don't add it to git. Git ignores both files in that folder.
- Links can change. If one stops working, search the web for `849 N Bunker Hill offering memorandum Colliers` or
  `CBRE Los Angeles Multifamily Figures Q3 2026`.
- The author gathered the comps from public listings on Apartments.com and Zillow. They may be out of date or incomplete,
  and are only for this example.

**Using another property?** Make a folder for it in `excel-model/case-studies/`, and add its OM, a recent market report for the
area, and your own comps with these columns:

- Rent comps: Name, Starting Rent, Beds, Sq Footage, Style, Notes
- Sales comps: Property, Neighborhood, Units, Bldg Sq Ft, Year Built, Sale Price, Price / Unit, Price / Sq Ft, Sale Date

The folder only keeps the files together. The app doesn't read it, so you attach them yourself in the next stage.

**Check:** `excel-model/` has `Value-Add-Apartment-Acquisition-Model_v0.967.xlsm`.

### Stage 2: Start the chat

1. In the app, choose **New**.
2. Choose **Attach** and select the OM, both comps files and the market report. You don't need to attach the model.
   It is already in the chat.
3. Open **Skills** under the message box and turn on `value-add-apartment-acquisition-model-v0967`.
4. Paste this and send it. The first line becomes the chat's name. You can change it later with the pencil beside it.

   ```text
   849 N Bunker Hill, LA

   Copy the Value-Add Apartment model from input/ to output/ and name the copy 849-N-Bunker-Hill-Model.xlsm. Don't change anything in it yet.

   Then list the files in input/ and say in one line what each one is.
   ```

5. If the agent asks to run a command, read it, then choose **Allow**.

**Check:** the **Files** panel on the right shows five files under **Input** and `849-N-Bunker-Hill-Model.xlsm` under
**Output**.

The new name matters. With it, this chat can offer to connect the workbook by itself. It can't while the copy has the blank
model's name.

### Stage 3: Open the model in Excel

1. In the **Files** panel choose **Show in Finder**, open the `output` folder, and open `849-N-Bunker-Hill-Model.xlsm`.
   Open it from there. The panel's download button makes a separate copy.
2. If Excel asks about macros, enable them only if you trust where the model came from. The agent doesn't need them. The
   model's own buttons do.
3. On the **Home** tab choose **Deal chat**. The panel shows a six-letter code, such as `KQTM-RW`.
4. In the browser, go to the **849 N Bunker Hill, LA** chat. It should say that the workbook is asking to connect. Type the
   code and choose **Connect**. If it doesn't ask, choose **Connect Excel** at the top of the chat.
5. Back in Excel, press Cmd+S. The workbook then remembers which chat it belongs to.

**Check:** the top of the panel says **Linked to this workbook**, and you can see the messages from stage 2.

The code lets this one workbook into this one chat. You don't need another for the rest of the case study, unless you restart
the app, disconnect the workbook, or save it under a new name. Closing the panel is fine. See
[When you need a new code](#turn-it-on).

Send the rest of the prompts from this panel.

### Stage 4: Clear the example deal

The blank model comes filled in with an example deal. Paste this:

```text
Clear the example deal out of this workbook, so it's ready for a new property.

- Clear only the typed-in example inputs, on every sheet including hidden ones, and the source notes that go with them.
- Keep every formula, label, format, dropdown and switch. If an input cell holds a formula, leave it alone.
- Don't add, delete or rename any rows or sheets.

When you're done, list what you cleared, and list any assumptions from the example that are still in the model.
```

**What to expect:** many cells show `#DIV/0!` or `#N/A` afterwards, because the model has no units, price or dates yet.
They should clear in the next stage.

**Check:** the unit mix, rents and purchase price on the **Underwriting** sheet are empty. Read the list of assumptions
that are still there. Some are inside formulas, such as renovation cost per unit and the rent increase after renovation.

### Stage 5: Build the baseline from the OM

```text
Build the baseline case in this workbook from the offering memorandum only. Don't use the rent comps, sales comps, market report or the web yet.

- Enter the OM's figures as stated. In column M, note the OM page for each input.
- Where the OM doesn't give an input the model needs, don't make one up quietly. Use a simple assumption, start its note with "ASSUMPTION", and list it for me to confirm.
- Don't type over formulas that aren't inputs. Check that sources equal uses and that the model's checks say OK.

Then compare the model with the OM's own claims in a table: price, units, rent, income, expenses, NOI, cap rate, loan, debt coverage and cash flow, for both current and pro forma. Explain every difference, and point out anything in the OM that doesn't add up.

Last, add a sheet called "Case comparison". Put the OM's claims in one column and the baseline's results in the next, as fixed values, including levered IRR and equity multiple.
```

This is the longest stage. Allow 10 to 15 minutes. If the agent asks to run a command or open a web page, read the request,
then allow or deny it.

**What to expect:** price, rents, expenses and the loan come from the OM. An OM often gives no exit cap rate, holding
period, rent growth or selling costs, so those are assumptions, and they can move the IRR a lot.

**Check:**

- Pick three inputs and find them on the OM page named in column M.
- Read every note that starts with ASSUMPTION. To change one, tell the agent the value you want and ask it to update the
  "Case comparison" sheet too.
- A match with the OM only shows that its math holds together. It doesn't show that its rents and expenses are right.

### Stage 6: Keep a copy of the baseline

Do this before you change anything else, so you can always go back to it.

1. Press Cmd+S in Excel.
2. Paste this:

   ```text
   I've saved the workbook. Copy output/849-N-Bunker-Hill-Model.xlsm to output/849-N-Bunker-Hill-Baseline.xlsm.

   Then check that the levered IRR, equity multiple and stabilized NOI saved in the copy match the open workbook. If they don't, tell me to save again. Don't change either file.
   ```

**Check:** both files are under **Output** in the app. Keep working in `849-N-Bunker-Hill-Model.xlsm`, and leave the
baseline file closed.

### Stage 7: Revise it with comps and market data

```text
Now revise this workbook using the rent comps, sales comps and market report in input/. The baseline is saved separately.

- Change only the inputs those files support. Update each changed input's note in column M with the file it came from and the reason.
- Say which baseline inputs you kept because no file supports a change. If you use anything from the web, name the source.
- Adjust for differences in size, age, location and concessions, or say why you can't.
- Check that sources equal uses and that the model's checks say OK.

Then add the revised results in a new column on the "Case comparison" sheet, as fixed values, with the change from the baseline beside them. Don't alter the OM and baseline columns.

Show me the same comparison here: NOI, cap rates, debt coverage, levered IRR and equity multiple, baseline against revised. List each input you changed, with the old value, new value and source. Then explain which changes moved the result most.
```

**Check:**

- The "Case comparison" sheet has the OM, the baseline and the revised case side by side.
- The baseline figures there still match the ones from stage 5.
- Each changed input names a file. Asking rents and rents after discounts aren't the same, so see how the agent treated
  specials in the rent comps.

### Stage 8: Review the result

1. Press Cmd+S to save the revised model.
2. Ask about anything that looks off. For example:

   ```text
   Which three assumptions matter most to the levered IRR? Test each one a little higher and lower without leaving the changes in the model.
   ```

3. Check the inputs yourself before you use the numbers. The agent can misread a table or choose a weak comp. Your results
   will differ from someone else's, and from one run to the next, because the assumptions can differ.

### If something goes wrong

| What you see | What to do |
|---|---|
| You don't like a change | Use Edit > Undo in Excel, more than once if needed. If that doesn't go back far enough, close the workbook without saving and open it again |
| You saved a change you don't want | For the baseline, copy `849-N-Bunker-Hill-Baseline.xlsm`. For the untouched model, ask the agent to copy it from `input/` again under a new name |
| The panel shows a code again | Type it into the **849 N Bunker Hill, LA** chat. This happens after the app restarts, and after you rename or copy the workbook |
| "Can't reach the app" | Start the app again. The panel then shows a new code to type into the chat |
| The agent says no workbook is linked | Open **Deal chat** in the workbook and wait for **Linked to this workbook**, then send the message again |
| "Excel didn't answer in time" | Finish editing any cell and close any open dialog in Excel. Then ask the agent to check the cells it was changing before it continues |
| The reply stops with an error | Send "Check what is already in the workbook, then carry on" |
| The agent edits a file, not the open workbook | Stop it, check the panel says **Linked to this workbook**, and tell it to use the open workbook |
