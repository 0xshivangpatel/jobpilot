# Jobpilot

Finds fresh jobs, tailors your resume and cover letter, applies on company sites, and lines up LinkedIn so you only press send. Runs on your own computer, with your own sign-ins.

## Start

**New here? Follow [SETUP.md](SETUP.md)**: every program to install, and how to make the Telegram bot and the Bitwarden account, step by step. In short:

You need [Google Chrome](https://www.google.com/chrome/) and [Python 3.11+](https://www.python.org/downloads/). For tailored documents you also need [Claude Code](https://claude.com/claude-code), signed in with `claude auth login`. Without it, your original resume is used.

```
git clone https://github.com/0xshivangpatel/jobpilot
```

Then open the folder and double-click **jobpilot.bat** (Windows) or run `./jobpilot.sh` (Mac, Linux).

The first start installs what it needs, asks about your country, city, job titles, level, languages and the usual form questions, and lets you sign in to each job site yourself. It begins in **practice mode**: company forms are filled in but not sent.

## Commands

Run these in the project folder. On Mac and Linux use `./jobpilot.sh` in place of `.\jobpilot`.

| Command | What it does |
|---|---|
| `.\jobpilot` | First time: setup. After that: find, tailor and apply |
| `.\jobpilot status` | Open the tracking page |
| `.\jobpilot answer` | Answer form questions it could not; each answer is remembered |
| `.\jobpilot send` | Open the applications waiting for your click |
| `.\jobpilot live` / `practice` | Turn automatic sending on or off |
| `.\jobpilot setup` / `login` | Change your answers, or sign in again |
| `.\jobpilot phone` | Connect Telegram, to approve applications from your phone |
| `.\jobpilot vault` | Connect Bitwarden or Vaultwarden, for accounts on employer sites |
| `.\jobpilot schedule 4` | Look for jobs every 4 hours, out of sight (Windows) |
| `.\jobpilot unschedule` | Stop that |

Searching and applying to company sites happen in the background. A window opens only for sign-in and for applications that need your click. Scheduled runs never open one.

## While you are away

`phone` connects your own Telegram bot ([how to make one](SETUP.md#5-approve-from-your-phone-telegram)). After that, each LinkedIn-style application arrives as a message with the job, the answers and the letter. Tap **Send application** or **Skip**. Nothing goes out without your tap, and if the form has changed since you approved it, it asks again. Questions it cannot answer are kept for `jobpilot answer`, or for the checklist Claude gives you; set `phone_questions: yes` to get them on Telegram as well. A tap sends the application even in practice mode. Jobs you missed come back as one list with **Send all**; write `send all` to the bot to get that list at any time.

`schedule` keeps it running with no window while the computer is on and you are signed in to Windows. It never keeps the computer awake: after sleep or a new sign-in it picks up where it left off within about 5 minutes. The messages pass through Telegram, so Telegram can see them, including answers such as salary.

## Accounts on employer sites

Many employers (anything on Workday, for example) want an account first. If you allow it in setup, Jobpilot makes one with a random password from your own Bitwarden or Vaultwarden, and signs in with it next time.

[Set it up here](SETUP.md#6-accounts-on-employer-sites-bitwarden). Bitwarden asks for your master password itself; Jobpilot never sees it.

It looks only at entries in the vault folder "Jobpilot" and never writes a password anywhere else. What it does keep is the unlocked session, encrypted for your Windows account (on Mac and Linux, in a file only your user can read), so that it works while you are away. That session can open the whole vault, so a separate Bitwarden account just for job sites is the safer choice. `bw lock` ends the session.

You still do CAPTCHAs and email confirmations. If a site emails you a code, Jobpilot keeps the form open for 10 minutes and asks for it on Telegram: send the code to your bot and it goes on. The code is not kept. It never makes or uses Google, Microsoft, LinkedIn or other general accounts.

## With Claude

Open this folder in Claude Code and it reads [CLAUDE.md](CLAUDE.md), which tells it to work hands off: check runs, fix what broke, and, if you connect your email and allow accounts in setup, open employers' confirmation links for you.

## Tailored to each posting

With Claude signed in (`claude auth login`), the summary, bullets, skill order and cover letter are fitted to each job description. Every changed line is checked twice: first for any number, name or tool your resume does not contain, then by a second reading that looks for anything claimed beyond it. A line that fails keeps your original wording. Set `tailor: always` in `data/profile.yaml` to hold applications back whenever tailoring is not possible. Tailored files are deleted once the application is sent.

If you gave your GitHub address in setup, the letter also names the public project of yours that best fits the job, going by its README. Forks and Jobpilot itself are never named. In `data/profile.yaml`, list any others to keep out under `projects_leave_out`, and your strongest under `projects_first`: those also come first in the resume's projects.

## Casting a wider net

`roles` are the titles it searches for. A list longer than 8 is spread over several runs. In `data/profile.yaml`, `searches` are broad words (such as `cyber`) searched on every run, several pages deep, `also_titles` are words that make any title count (such as `cyber`), and `exclude` are themes to leave out (such as `cctv`).

On LinkedIn it also opens up to 15 a run of the similar jobs shown under postings that fit, if they are less than a week old. LinkedIn links saved in `data/more_jobs.txt` are looked at on the next run too. All of them have to pass the same checks.

## Schools on long forms

Some employers ask for the degree of each school. Add them to `data/profile.yaml` and they are filled in:

```yaml
education:
  - {school: Example University, degree: Bachelor of Technology, field: Computer Science}
```

## Where it looks

| Source | Countries | Finds jobs | Applies |
|---|---|---|---|
| Greenhouse, Lever, Ashby company boards | All | Yes | Automatically |
| LinkedIn | All | After sign-in | You press send. Many jobs lead to a company's own site instead |
| Naukri | India | Yes | You press send |
| XING, Arbeitsagentur, Jobware, Berlin Startup Jobs, Arbeitnow | Germany | Yes | You press send, or finish on the company's site |
| Personio company boards | Mostly Germany | Yes | You press send |
| SmartRecruiters company boards | All | Yes | By hand; its forms cannot be filled in yet |
| Indeed | All | Blocked automated browsing when tested; skipped with a note | No |
| StepStone | Germany | Not included: it refuses automated access | No |

India, Germany, the US, the UK and Canada have local settings. Other countries use LinkedIn and company boards. Add companies, countries or job sites in [`platforms.yaml`](jobpilot/platforms.yaml); most sites need only four lines there.

## How it decides

- **Order:** under 6 hours old first, then 24 hours, 3 and 7 days, then up to two weeks unless you choose otherwise. Anything older is left out (setup asks for your own limit; later, change `max_age_days` in `data/profile.yaml`), and so are LinkedIn jobs that were reposted and already have over 100 applicants. How well a job fits only orders jobs within a group.
- **Level:** junior means no senior or mid titles, and no postings asking for more than 2 years.
- **Language:** postings written in German, or asking for fluent German, are skipped unless you list German.
- **Unclear details** are let through rather than dropped.

## What it will not do

- **Make things up.** Resume lines are reworded only from what your resume says, and checked as described above. Letters and drafted answers containing a number found nowhere in your documents are thrown away. Still read what it sends: the checks cannot catch every mistake.
- **Guess personal or legal answers.** It asks you once and remembers.
- **Get past CAPTCHAs, blocks or sign-in pages**, or read your passwords. Those jobs go to "Needs you".
- **Apply twice.** An application is recorded before the button is pressed, so a crash cannot repeat it.

## Before you use it

Many job sites, LinkedIn among them, prohibit automated activity and may restrict accounts that use it. That risk is yours. Limits are low by default: 25 applications a day, 10 on LinkedIn. To send automatically on a site that starts as your click, set it to `auto` under `modes` in `data/profile.yaml`. LinkedIn always needs your click or your tap.

Practice mode attaches your resume to real forms, and some sites receive a file as soon as it is attached. Tabs opened for your click are real in practice mode too.

Everything about you, including signed-in browser sessions, is in the `data` folder. Git ignores it. Never share it. With Claude Code signed in, your resume and the job text are sent to Claude for tailoring.

## Development

`sh tests/run_all.sh` runs everything against practice sites on your own computer. Nothing is sent anywhere.

[MIT licence](LICENSE)
