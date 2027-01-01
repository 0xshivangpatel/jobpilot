#!/bin/sh
# Each group has its own data folder and port, so they run side by side.
PY=.venv/Scripts/python; [ -x "$PY" ] || PY=.venv/bin/python; [ -x "$PY" ] || PY=python
L=$(mktemp -d); for t in test_logic test_resume test_apply.Auto test_apply.Stops test_apply.Modes test_apply.OneClick test_phone.Phone.test_send_only_after_tap test_phone.Phone.test_changed_form_is_not_sent test_phone.PhoneMore test_phone.PhoneRest test_phone.PhoneLost test_phone.PhoneCode test_phone.PhoneCodeMore test_phone.PhoneAll test_accounts.Accounts.test_makes_account_then_applies test_accounts.Accounts.test_waits_for_vault_then_retries test_accounts.Refuses; do (timeout 110 $PY -m unittest tests.$t > "$L/$t" 2>&1; echo "exit $?" >> "$L/$t") & done; wait
for f in "$L"/*; do echo "#### $(basename $f)"; tail -c ${1:-1500} "$f"; done
! grep -Lx "exit 0" "$L"/* | grep -q .
