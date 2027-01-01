import atexit, os, shutil, tempfile
from pathlib import Path
D = tempfile.mkdtemp(prefix="jobpilot-test-"); atexit.register(shutil.rmtree, D, True)
os.environ.update(JOBPILOT_DATA=D, JOBPILOT_HEADLESS="1", JOBPILOT_QUIET="1", JOBPILOT_PAUSE="0")
from jobpilot import config, tailor
(Path(D) / "cv.pdf").write_bytes(b"%PDF-1.4 test")
P = dict(full_name="Asha Rao", email="asha@example.com", phone="+910000000000", city="Pune", country="India", locations=["any"], roles=["Software Engineer"], level="junior", years_experience="1",
  workplace=["any"], employment=["full-time"], linkedin="https://linkedin.com/in/example", github="", portfolio="", notice_period="30 days", current_salary="", expected_salary="800000", work_authorized="yes",
  needs_sponsorship="no", relocate="yes", accept_privacy="yes", resume_file=str(Path(D) / "cv.pdf"), letter_file="", live=True, daily_limit=25, linkedin_daily_limit=10, max_age_days=30, modes={})
def no_model(prompt): raise tailor.Unavailable("switched off in tests")
tailor.ask_model = no_model
