"""Practice data of module 12: only on a PC, never on a server. Nothing here is a price.

The plans are called A, B and C and cost 0, as the owner wants until he names them and their prices. The invoices carry one line with an invented amount
in XTS, the ISO code that is kept for tests: it is no money, and the line says "practice amount, not a price".
Every school that has no licence yet gets one; plans and invoices come once.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from school import db
from school.people import by_email
from school.settings import practice

from . import api

PLANS = [("A", "Plan A", ["quizzes", "reports", "assistant"], 40), ("B", "Plan B", ["quizzes", "reports", "offline", "assistant", "camera", "api", "avatars"], 120),
         ("C", "Plan C", ["quizzes", "reports", "offline", "assistant", "camera", "api", "avatars"], None)]
# per practice school: plan, seats, what is switched on. A school that is not here (Cedar Hill, the school of the show) gets plan C with everything.
# Haifa and Cedar Hill have `api`, so that module 11 can be shown; Bergen has not, so that its pages show what a school without it reads.
SCHOOLS = {"Haifa Practice School": ("B", 30, ["quizzes", "reports", "offline", "assistant", "camera", "api", "avatars"]), "Bergen Practice School": ("A", 15, ["quizzes", "reports", "assistant"])}
PRACTICE_LINE = "Practice amount, not a price"


def _id(made) -> str:
    """The calls give back a row or a model: both have an id."""
    return str(made["id"] if isinstance(made, dict) else made.id)


def _add_months(day: date, months: int) -> date:
    y, m = divmod(day.month - 1 + months, 12)
    return date(day.year + y, m + 1, 1)


def build() -> list[str]:
    me = by_email("platform@uavatar.example")
    if not practice() or me is None:
        return []
    with db.platform() as c:
        plans = {r["code"]: r["id"] for r in c.execute("select id, code from licences.plan").fetchall()}
        first_time = not plans
        without = c.execute("select s.id, s.name from core.school s where not exists (select from licences.licence l where l.school_id = s.id) order by s.name").fetchall()
        today = c.execute("select current_date as d").fetchone()["d"]
    if first_time:
        for code, name, functions, hours in PLANS:
            plans[code] = _id(api.new_plan(api.PlanIn(code=code, name=name, price=Decimal("0"), currency="XTS", functions=functions, hours_month=hours), me=me))
    done = []
    start = _add_months(today.replace(day=1), -4)  # the school year began four months ago
    for school in without:
        code, seats, on = SCHOOLS.get(school["name"], ("C", 200, ["quizzes", "reports", "offline", "assistant", "camera", "api", "avatars"]))
        ends = today + timedelta(days=12) if code == "A" else _add_months(start, 12) - timedelta(days=1)  # Bergen ends soon: the page shows the warning
        made = api.new_licence(api.LicenceIn(school_id=school["id"], plan_id=plans[code], starts_on=start, ends_on=ends, seats=seats, note="Practice licence"), me=me)
        for key in on:
            api.switch(school["id"], key, api.SwitchIn(on=True), me=me)
        if first_time and school["name"] in SCHOOLS:
            invented = {"A": [Decimal("450.00")], "B": [Decimal("1200.00"), Decimal("900.00")]}[code]
            for i, amount in enumerate(invented):
                begin = _add_months(start, 4 * i)
                bill = api.new_invoice(api.InvoiceIn(licence_id=_id(made), period_from=begin, period_to=_add_months(begin, 4 if i == 0 else 3) - timedelta(days=1),
                                                     extra=[api.Extra(text=PRACTICE_LINE, amount=amount)]), me=me)
                if i == 0 and code == "B":
                    api.paid(_id(bill), api.Paid(paid_on=today, note="Practice: marked by hand"), me=me)
        done.append(school["name"])
    return done
