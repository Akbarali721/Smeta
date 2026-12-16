from app import db, plans


def give_plan(plan="firma", company_id=1, days=30):
    with db.connect() as con:
        db.set_plan(con, company_id, plan, plans.extended("", days))
