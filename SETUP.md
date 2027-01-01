# Setting up Jobpilot

About 20 minutes, once. Steps 1 to 3 are needed. Steps 4 to 7 are optional, and you can add them later.

If you use [Claude Code](https://claude.com/claude-code), open this folder in it and say "help me set up Jobpilot". It installs what it can and leaves the passwords and sign-ins to you.

On Mac and Linux, type `./jobpilot.sh` wherever this page says `.\jobpilot`.

## 1. Install the programs

| Program | Needed for | Windows | Mac |
|---|---|---|---|
| [Google Chrome](https://www.google.com/chrome/) | everything | `winget install Google.Chrome` | `brew install --cask google-chrome` |
| [Python 3.11 or newer](https://www.python.org/downloads/) | everything | `winget install Python.Python.3.13` | `brew install python` |
| [Git](https://git-scm.com/downloads) | downloading and updating | `winget install Git.Git` | `brew install git` |
| [Claude Code](https://claude.com/claude-code) | tailored resumes (step 4) | `winget install Anthropic.ClaudeCode` | `brew install --cask claude-code` |
| [Node.js](https://nodejs.org/) | Bitwarden (step 6) | `winget install OpenJS.NodeJS.LTS` | `brew install node` |

Afterwards, **close the terminal and open a new one**, or it will not find them. On Linux, use your package manager or the links.

## 2. Download Jobpilot

```
git clone https://github.com/0xshivangpatel/jobpilot
cd jobpilot
```

Later, `git pull` in this folder gets you the newest version. Your own data is kept.

## 3. First start

Have your resume ready as a PDF or Word (.docx) file. Then run:

```
.\jobpilot
```

It installs its own parts, then asks about you: country, job titles, level, how old a job posting may be, notice period, pay, and so on. Press Enter to leave a question for later. Next, Chrome opens so that you can sign in to LinkedIn and the other job sites. Jobpilot never sees those passwords; the sign-ins stay in its own Chrome profile.

It starts in **practice mode**: company forms are filled in, not sent.

Check `data/resume.json` for mistakes if Claude Code was signed in during this step. Tailored resumes are built only from that file.

## 4. Tailored resumes: Claude

```
claude auth login
```

Sign in when the browser opens. You need a Claude account that includes Claude Code. If you did step 3 first, run `.\jobpilot setup` once more so that your resume is read in. Without Claude, your original resume is sent.

## 5. Approve from your phone: Telegram

Everyone makes their own bot. It is free and takes a minute.

1. Install Telegram on your phone and sign in.
2. Search for **@BotFather**, the one with the blue tick, and open it.
3. Send `/newbot`. Give it any name, such as `My Jobpilot`, then a username that ends in `bot`, such as `asha_jobs_bot`.
4. BotFather replies with a **token**, like `1234567890:AAE...`. It is the bot's password, so don't show it to anyone, post it, or paste it into a chat.
5. On your computer, run `.\jobpilot phone` and paste the token. Nothing appears while you paste; press Enter.
6. It shows your bot's name and a 6-digit code. Open your bot in Telegram, press **Start**, and send it the code.

The bot answers "Connected". It listens only to you, even if others find it.

- **"Telegram did not accept that token":** copy the whole token again, with the part before the colon.
- **"Another program is listening to this bot":** use a bot that only Jobpilot uses.
- **The token got out:** send `/revoke` to @BotFather, then run `.\jobpilot phone` with the new one.

## 6. Accounts on employer sites: Bitwarden

Many employers want an account before you can apply. Jobpilot can make these with random passwords, kept in your Bitwarden.

1. Create a free account at [bitwarden.com](https://bitwarden.com/). A separate one just for job sites is the safer choice. Keep the master password somewhere safe: nobody can recover it for you.
2. Note which region you chose, **bitwarden.com** or **bitwarden.eu**. They are separate, and signing in to the wrong one fails.
3. Install its command line: `npm install -g @bitwarden/cli`
4. Run `.\jobpilot vault`. Press Enter for bitwarden.com, type `eu` for bitwarden.eu, or type the address of your own Vaultwarden.
5. Bitwarden itself asks for your email and master password, and perhaps a code it has emailed you.
6. Run `.\jobpilot setup` and answer `yes` to creating accounts and, if you agree to it, to accepting the sites' terms.

It uses only a vault folder called "Jobpilot". If it later says the vault is locked, run `.\jobpilot vault` again. On Mac and Linux the unlocked session is kept in a file only your user can read, not encrypted.

**"npm" or "bw" is not recognized:** install Node.js from step 1, then open a new terminal.

## 7. Run by itself

On Windows, this looks for jobs every 4 hours without opening windows:

```
.\jobpilot schedule 4
```

Leave the computer on and stay signed in to Windows. `.\jobpilot unschedule` stops it. On Mac and Linux, have `./jobpilot.sh away 4` start at login.

## When you are ready

Look at what it found with `.\jobpilot status`. Read [Before you use it](README.md#before-you-use-it), then run `.\jobpilot live` to let it send company applications by itself. LinkedIn always waits for your click or tap, and a tap in Telegram sends even in practice mode.
