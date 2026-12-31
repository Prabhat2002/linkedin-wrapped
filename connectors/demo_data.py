"""Synthetic demo dataset. 100% fictional people and content - clearly labelled
as DEMO everywhere it is shown. Deterministic for a given seed/today."""
from __future__ import annotations

import random
from datetime import date, datetime, timedelta

import pandas as pd

from connectors.data_normalizer import SCHEMA, Dataset, finalize_dataset

OWNER = "Alex Morgan"

FIRST = ["Priya", "Daniel", "Sofia", "Kenji", "Amara", "Lucas", "Mei", "Omar", "Hannah", "Rahul",
         "Elena", "Tariq", "Grace", "Mateo", "Nora", "Ivan", "Zoe", "Arjun", "Lena", "Samir"]
LAST = ["Shah", "Weber", "Rossi", "Tanaka", "Okafor", "Silva", "Chen", "Haddad", "Larsen", "Iyer",
        "Petrov", "Rahman", "Kim", "Ortiz", "Novak", "Dubois", "Singh", "Berg", "Costa", "Ali"]
COMPANIES = ["Northwind Labs", "Contoso Cloud", "Fabrikam Systems", "Globex Analytics",
             "Initech Software", "Umbrella Data", "Hooli Mobility", "Stark Industries IT",
             "Wayne Logistics", "Acme Robotics"]
POSITIONS = ["Software Engineer", "Senior Engineer", "Engineering Manager", "Data Scientist",
             "Product Manager", "Recruiter", "Solutions Architect", "Director of Engineering",
             "QA Lead", "Founder"]

POST_TEXTS = [
    ("How we cut our data pipeline latency by 40% with incremental processing #dataengineering #cloud", "tech"),
    ("Excited to share that I completed my cloud architecture certification! #milestone #learning", "milestone"),
    ("Great takeaways from the developer summit today - AI agents are moving fast #AI #events", "events"),
    ("Three lessons from migrating a legacy system to the cloud #cloud #lessons", "tech"),
    ("Celebrating one year in my current role. Grateful for the team! #milestone #career", "milestone"),
    ("Hosting a panel on responsible AI next month - join us #AI #events", "events"),
    ("Hot take: observability is a product feature, not an afterthought #devops", "tech"),
    ("Sharing my reading list for engineering leaders #books #leadership", "other"),
]

# Referral threads: (state we expect, [(direction, text, hours_after_previous)])
REFERRAL_THREADS = [
    ("confirmed", [("in", "Hi Alex, could you please refer me for job ID REF4821? I am a strong fit.", 0),
                   ("out", "Sure, please share your resume.", 5),
                   ("in", "Shared the resume, thank you!", 2),
                   ("out", "I have referred you, referral submitted.", 20),
                   ("in", "Got the confirmation email from the portal, thanks a lot!", 6)]),
    ("submitted", [("in", "Hello, I need a referral for requisition REF5107 please.", 0),
                   ("out", "Done - I have referred you for the role.", 30),
                   ("in", "Thank you so much!", 3)]),
    ("promised", [("in", "Hi, would you refer me for job REF5532?", 0),
                  ("out", "Will do, let me check the role and refer you this week.", 12)]),
    ("declined", [("in", "Can you refer me for the opening REF6001?", 0),
                  ("out", "Sorry, I am unable to refer for this role.", 8)]),
    ("redirected", [("in", "Please refer me for REF6120.", 0),
                    ("out", "This one is not open for referral, please apply directly through the careers site.", 10)]),
    ("awaiting_info", [("in", "Referral request for REF6344, thanks in advance.", 0),
                       ("out", "Please send your resume and the job ID details.", 6)]),
    ("awaiting_my_reply", [("in", "Hi Alex, I would love a referral for REF6502.", 0),
                           ("out", "Hello! Thanks for reaching out.", 9),
                           ("in", "Just checking if you had a chance to see this?", 72)]),
    ("other_replied", [("in", "Could you refer me for REF6650?", 0),
                       ("out", "Thanks for reaching out, all the best with the search!", 14)]),
    ("no_reply", [("in", "Hi Alex, kindly refer me for REF6711. Sharing my profile.", 0)]),
    ("no_reply", [("in", "Hello, I am looking for a referral for job ID REF6890.", 0)]),
]

CHAT_THREADS = [
    [("in", "Hi Alex, loved your post about pipeline latency. Do you have a repo to share?", 0),
     ("out", "Thanks! I will share a write-up soon.", 6)],
    [("in", "Hey! Are you attending the developer summit next week?", 0),
     ("out", "Yes, planning to. Let's meet for coffee.", 3),
     ("in", "Great, can you send the time that works for you?", 4)],
    [("out", "Hi, thanks for connecting. Would love to hear about your team.", 0),
     ("in", "Happy to chat, how about Friday?", 22),
     ("out", "Friday works. I will get back with a time.", 5)],
    [("in", "Hi Alex, we have an opening for a Senior Engineer. Are you open to a conversation?", 0)],
    [("in", "Could you review my CV and give feedback? Would be very helpful.", 0)],
    [("in", "Congrats on the certification!", 0), ("out", "Thank you, appreciate it!", 2)],
]


def _dt(base: datetime, hours: float) -> datetime:
    return base + timedelta(hours=hours)


def build_demo_dataset(today: date | None = None, seed: int = 7) -> Dataset:
    today = today or date.today()
    rng = random.Random(seed)
    year = today.year
    year_start = datetime(year, 1, 1)
    horizon_days = max(60, (datetime(today.year, today.month, today.day) - year_start).days - 2)

    def rand_dt(lo_days=0, hi_days=None):
        hi = horizon_days if hi_days is None else hi_days
        return year_start + timedelta(days=rng.uniform(lo_days, hi), hours=rng.uniform(7, 21))

    def person():
        return f"{rng.choice(FIRST)} {rng.choice(LAST)}"

    # ---- connections (3 years of history)
    conn_rows = []
    for i in range(480):
        when = datetime(year - 2, 1, 1) + timedelta(days=rng.uniform(0, 365 * 2 + horizon_days))
        f, l = person().split(" ")
        conn_rows.append([f, l, rng.choice(COMPANIES), rng.choice(POSITIONS), when])
    connections = pd.DataFrame(
        conn_rows, columns=["first_name", "last_name", "company", "position", "connected_on"]
    )

    # ---- posts
    post_rows = []
    for i in range(22):
        text, _cat = POST_TEXTS[i % len(POST_TEXTS)]
        when = rand_dt()
        base = {"tech": 5200, "milestone": 4300, "events": 3100, "other": 1800}[_cat]
        post_rows.append([when, f"{text} (demo post {i + 1})", f"https://example.com/demo/post/{i + 1}",
                          "PUBLIC", float(int(base * rng.uniform(0.5, 1.6))),
                          float(rng.randint(15, 220)), float(rng.randint(1, 30))])
    posts = pd.DataFrame(post_rows, columns=SCHEMA["posts"]["cols"])

    # ---- messages
    msg_rows = []
    cid = 0

    def add_thread(turns, start_day_lo=0):
        nonlocal cid
        cid += 1
        partner = person()
        t = rand_dt(start_day_lo, max(start_day_lo + 1, horizon_days - 6))
        for direction, text, gap in turns:
            t = _dt(t, gap)
            if t.date() > today:
                t = datetime(today.year, today.month, today.day, 9, 0)
            sender, recipient = (partner, OWNER) if direction == "in" else (OWNER, partner)
            msg_rows.append([f"demo-{cid}", sender, recipient, t, "", text, "INBOX"])

    for _state, turns in REFERRAL_THREADS:
        add_thread(turns)
    for turns in CHAT_THREADS * 3:
        add_thread(turns)
    messages = pd.DataFrame(
        msg_rows,
        columns=["conversation_id", "sender", "recipient", "date", "subject", "content", "folder"],
    )
    messages["direction"] = ""
    messages["partner"] = ""

    comments = pd.DataFrame(
        [[rand_dt(), f"https://example.com/demo/c/{i}", "Great insights, thanks for sharing!"]
         for i in range(60)], columns=["date", "link", "text"])
    reactions = pd.DataFrame(
        [[rand_dt(), rng.choice(["LIKE", "LIKE", "PRAISE", "INTEREST", "APPRECIATION", "EMPATHY"]),
          f"https://example.com/demo/r/{i}"] for i in range(420)], columns=["date", "type", "link"])

    positions = pd.DataFrame(
        [["Northwind Labs", "Senior Software Engineer", "Cloud & data platform", "Remote",
          datetime(year - 1, 3, 1), pd.NaT],
         ["Contoso Cloud", "Software Engineer", "Backend services", "Berlin",
          datetime(year - 5, 6, 1), datetime(year - 1, 2, 1)],
         ["Initech Software", "Junior Developer", "Web apps", "Pune",
          datetime(year - 8, 7, 1), datetime(year - 5, 5, 1)]],
        columns=SCHEMA["positions"]["cols"])
    education = pd.DataFrame(
        [["Demo Institute of Technology", "B.Tech Computer Science", datetime(year - 12, 8, 1),
          datetime(year - 8, 5, 1)]], columns=SCHEMA["education"]["cols"])
    certifications = pd.DataFrame(
        [["Cloud Architect Associate", "Demo Cloud Academy", datetime(year, 2, 10), pd.NaT],
         ["Data Engineering Professional", "Demo Data Institute", datetime(year, 6, 18), pd.NaT],
         ["Agile Practitioner", "Demo Agile Org", datetime(year - 2, 4, 2), pd.NaT]],
        columns=SCHEMA["certifications"]["cols"])
    skills = pd.DataFrame({"name": ["Python", "SQL", "Cloud Architecture", "Data Engineering",
                                    "Kubernetes", "System Design", "Leadership", "Spark",
                                    "Observability", "Mentoring", "APIs", "Terraform"]})
    learning = pd.DataFrame(
        [[f"Demo course {i + 1}", rng.choice(["Course", "Video", "Learning Path"]), rand_dt(),
          rand_dt() if i % 3 == 0 else pd.NaT, "No"] for i in range(15)],
        columns=SCHEMA["learning"]["cols"])
    invitations = pd.DataFrame(
        [[person(), OWNER, rand_dt(), "Hi, let's connect", "INCOMING"] for _ in range(6)]
        + [[OWNER, person(), rand_dt(), "", "OUTGOING"] for _ in range(14)],
        columns=SCHEMA["invitations"]["cols"])
    endorsements = pd.DataFrame(
        [[rand_dt(), rng.choice(["Python", "SQL", "Cloud Architecture"]), *person().split(" ")]
         for _ in range(12)], columns=SCHEMA["endorsements"]["cols"])

    ds = Dataset(
        profile={"first_name": "Alex", "last_name": "Morgan",
                 "headline": "Senior Software Engineer | Cloud & Data (DEMO)",
                 "summary": "Fictional demo profile used to preview LinkedIn Wrapped.",
                 "location": "Remote", "industry": "Software"},
        manual_stats={"followers": 5230, "profile_views": 1240, "post_impressions": None,
                      "search_appearances": 310},
        sources=["Synthetic demo data"], is_demo=True, owner_name=OWNER,
        connections=connections, messages=messages, posts=posts, comments=comments,
        reactions=reactions, positions=positions, education=education,
        certifications=certifications, skills=skills, learning=learning,
        invitations=invitations, endorsements=endorsements,
    )
    return finalize_dataset(ds)
