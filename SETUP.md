# Set up RE Financial Model on your Mac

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

## 1. What you need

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

## 2. Get the app

On this project's GitHub page, choose **Code** and copy the HTTPS address. Put it in place of `<repository address>`:

```sh
git clone <repository address> RE-financial-model
cd RE-financial-model
```

Run every command below from this folder. Then install what the app needs and build its pages:

```sh
uv sync
(cd web && npm ci && npm run build)
```

`uv sync` also downloads Python 3.12 if your Mac doesn't have it.

## 3. Connect it to Claude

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

## 4. Start it

```sh
uv run python main.py
```

Open <http://localhost:8010>. Leave the Terminal window open while you use the app. To stop it, press Ctrl+C there.

To check that it works, choose **New**, type "What can you help me with?" and send it.

## 5. Add your Excel model and skills

**Model.** Copy the blank `.xlsx` or `.xlsm` files you start deals from into `excel-model/`. Each new chat gets its own
copy. See [excel-model/README.md](excel-model/README.md). Git ignores this folder, so everyone adds their own.

**Skills.** A skill teaches the agent how to do a task. On the **Skills** page choose **Upload skill**, or drop a
`.skill` or `.zip` file there. Then turn it on in a chat from the **Skills** menu under the message box.

Two skills come with the app: one that reviews a deal's assumptions, and one by [Adventures in CRE](https://www.adventuresincre.com/)
for their Value-Add Apartment Acquisition Model. The second includes a copy of the model, and has
[its own licence](skills/skills/value-add-apartment-acquisition-model-v0967/LICENSE.txt).

Skills are saved in `skills/`, which git does track. If you add one that shouldn't be shared, don't commit it.

## 6. Add the Excel add-in

The add-in puts a **Deal chat** button on Excel's Home tab. It opens the chat for a deal beside the workbook, and the
agent there can read and change the workbook.

How it works: the app on your Mac also serves the add-in's panel, at `https://localhost:8011`. Excel only loads add-ins
over HTTPS, so your Mac has to trust a certificate for `localhost`.

**Everyone makes their own certificate.** A certificate only works with its private key. If people shared one, anyone
holding that key could pose as `localhost` on every Mac that trusts it. The steps below make a new pair on your Mac, in
`data/certs/`, which git ignores. Never send those files to anyone or copy them from someone else.

### The quick way

Open Excel once, so that its folders exist. Then:

```sh
./excel-addin/install.sh
```

It builds the panel, makes your certificate, and adds the add-in to Excel. macOS asks for your password, to trust the
certificate. Then go to [Turn it on](#turn-it-on).

### Step by step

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

### Turn it on

1. Restart the app: press Ctrl+C where it runs, then `uv run python main.py`. It should print
   `Excel add-in ready on https://localhost:8011`.
2. Open <https://localhost:8011/excel.html> in Safari. It should load without a certificate warning, and tell you to
   open the page from Excel.
3. Save your work, quit Excel with Cmd+Q, and open your deal's workbook.
4. On the **Home** tab choose **Deal chat**. If it isn't there, look in **Home > Add-ins > RE Financial Model**.
5. Choose the deal's chat, or start a new one. Save the workbook, because the link is stored in it.
6. Ask "What is the going-in cap rate in this workbook?" to check that the agent can read it.

The app has to be running while you use the add-in. The agent changes a linked workbook without asking. To take a change
back, use Undo in Excel.

## 7. Stay safe

- **One person, one computer.** The app has no user accounts and only answers this Mac. Don't put it on a server or
  share its port.
- **Commands run as you.** An approved command can do anything your Mac account can. Read a request before you allow it.
- **Auto-allow** stops the agent from asking, in every chat, until you switch it off. It stays on after a restart. Leave
  it off unless you are watching.
- **Skills** can contain scripts and instructions that the agent follows. Only add ones from people you trust.
- **Your deal files** stay on your Mac, but what the agent reads is sent to Anthropic. Check that your firm allows that.
- **Check the numbers** before you use them in a decision.

## 8. Update, back up and remove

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

## 9. Fix problems

| What you see | What to do |
|---|---|
| "address already in use" for port 8010 | The app may already be running in another window. If something else uses the port, start it on another one: `PORT=8020 uv run python main.py`, and open <http://localhost:8020> |
| "The Excel add-in is off: port 8011 isn't free" | Stop the other program or the other copy of the app. The add-in can't use a different port |
| "AGENT_AUTH=api_key needs ANTHROPIC_API_KEY to be set" | Check both lines in `.env`. The key's line must not start with `#` |
| The page says you aren't signed in to Claude | The app is using `AGENT_AUTH=plan`. Set up your API key as in step 3 |
| "The web interface is not built yet" | Run `(cd web && npm ci && npm run build)`, then restart the app |
| After an update, a button is grey or gives an error such as "Method Not Allowed" | The old app is still running. Stop it, start it again, and reload the page |
| A certificate warning, or an empty or failed panel in Excel | Check that the app is running, then open <https://localhost:8011/excel.html> in Safari. If Safari warns you, run `./excel-addin/install.sh` again |
| No **Deal chat** button | Quit Excel with Cmd+Q, not just the window, and open it again. Look in **Home > Add-ins**. If it still isn't there, run `./excel-addin/install.sh` again. Work Macs can block add-ins, so you may have to ask IT |
| "Open Excel once on this Mac" | Open Excel, close it, and run the script again |
| `node` or `uv` isn't found | Install it as in step 1, then open a new Terminal window |

## 10. What hasn't been tested

- **Windows and Linux.** Not supported. The add-in's installer and **Show in Finder** only work on a Mac, and nobody has
  run the rest there.
- **Macs with an Intel processor**, and macOS versions other than 15.
- **Excel on the web, on iPad or on Windows**, and add-ins sent out by a company's Microsoft 365 administrator.
- **More than one person using the same copy of the app.** It isn't built for that.
- **Recalculating outside Excel.** The app can't recalculate a saved workbook by itself. Link it with the add-in, or open
  it in Excel and save it.
