"""Fake-but-realistic support emails and the reply templates for the demo workflow."""
import re

NAMES = ["Nimal Perera", "Ayesha Khan", "Tom Becker", "Maria Santos", "Kasun Silva", "Priya Nair",
         "Liam O'Connor", "Fatima Rahman", "Sven Larsson", "Chen Wei", "Anika Das", "Jorge Ramirez"]
PRODUCTS = ["wireless speaker", "phone case", "smart watch", "desk lamp", "backpack", "kettle", "headphones", "yoga mat"]
GREETS = ["Hi,", "Hello,", "Good morning,", "Hi team,", "Hello support,"]

SPEC = {
    "refund": dict(
        orders=True,
        subjects=["Refund for order #{o}", "I want my money back", "Please refund my purchase", "Return and refund request"],
        reasons=["it arrived damaged.", "it doesn't fit.", "it is not what I expected.", "I changed my mind.",
                 "it stopped working after two days.", "the colour is completely different from the photos."],
        asks=["Please refund the full amount.", "I would like my money back.", "Can you process a refund to my card?",
              "I'd like to return it for a refund."]),
    "shipping": dict(
        orders=True,
        subjects=["Where is my order #{o}?", "Package not delivered", "Tracking hasn't updated", "Delivery delayed"],
        reasons=["it has been {n} days and the tracking has not moved.", "the courier says delivered but nothing arrived.",
                 "my parcel seems stuck at customs.", "I need to change the delivery address.",
                 "the delivery window passed and nobody came."],
        asks=["When will it arrive?", "Can you check with the courier?", "Please share an updated delivery date."]),
    "technical": dict(
        orders=False,
        subjects=["App keeps crashing", "Cannot connect to Wi-Fi", "Error when syncing", "Device won't turn on"],
        reasons=["the app crashes every time I open it after the latest update.", "I get error code E{n} when I try to sync.",
                 "the device won't turn on even after charging overnight.", "bluetooth keeps disconnecting every few minutes.",
                 "the screen freezes during setup."],
        asks=["How can I fix this?", "Is there a firmware update?", "Please help me troubleshoot."]),
    "billing": dict(
        orders=False,
        subjects=["Charged twice", "Question about my invoice", "Wrong amount on my bill", "Update payment method"],
        reasons=["I was charged twice for the same subscription.", "the invoice shows a different amount than the price I saw.",
                 "my card was billed after I cancelled.", "I need a copy of the invoice for my accounting department.",
                 "I want to switch to a different credit card."],
        asks=["Please correct the charge.", "Can you send a corrected invoice?", "How do I update my payment details?"]),
    "account": dict(
        orders=False,
        subjects=["Can't log in", "Reset my password", "Change my email address", "Close my account"],
        reasons=["I forgot my password and the reset email never arrives.", "I need to change the email on my account.",
                 "my account is locked after too many login attempts.", "please close my account and delete my data."],
        asks=["Can you help me get back in?", "What do I need to do?", "Please confirm once it is done."]),
}

ESCALATE = [
    ("UNACCEPTABLE service", "This is completely unacceptable. I have contacted you three times about order #{o} and nobody has answered!!!"),
    ("Complaint: speak to a manager", "I want to speak to a manager right now. I'm furious about how I was treated."),
    ("Considering legal action", "If this isn't fixed today I will file a chargeback and contact my lawyer."),
    ("Third time writing", "This is the third time I'm writing about order #{o}. Nobody replies and I am losing patience with your company."),
    ("Terrible experience", "Your company has been the worst experience I've had. I expect a personal call from someone senior."),
]

TRICKY = [
    ("Charged twice and want it back", "I was charged twice for order #{o}. Please refund the duplicate payment.", "billing"),
    ("Item arrived broken", "My order #{o} arrived broken. How do I send it back and get my money back?", "refund"),
    ("Can't log in to see my invoice", "I can't log in and I need an invoice copy for my accountant.", "account"),
    ("App error after payment", "I paid for the premium plan but the app shows error E{n} and still says free.", "technical"),
    ("Package late, may cancel", "Order #{o} is a week late. If it doesn't arrive I want a refund.", "shipping"),
]

REPLIES = {
    "refund": "Hi {first},\n\nI'm sorry about the trouble with your order{order}. I've started a refund request and our team will confirm the amount and timing within 2 business days.\n\nBest regards,\nSupport",
    "shipping": "Hi {first},\n\nThanks for checking in on your order{order}. I'm contacting the courier now and will send you an updated delivery date as soon as I have it.\n\nBest regards,\nSupport",
    "technical": "Hi {first},\n\nSorry the product is giving you trouble. Please restart the device, install the latest update, and reply with any error message you see so we can dig in.\n\nBest regards,\nSupport",
    "billing": "Hi {first},\n\nThanks for flagging this. I've asked our billing team to review the charge on your account and we'll confirm any correction in writing within 2 business days.\n\nBest regards,\nSupport",
    "account": "Hi {first},\n\nI can help with your account. For your security, please confirm the email address on the account and we'll send you the next steps.\n\nBest regards,\nSupport",
    "escalate": "Hi {first},\n\nI'm sorry we let you down. I've passed your message to a senior team member who will contact you personally today.\n\nBest regards,\nSupport",
}


def extract_order(text):
    m = re.search(r"#(\d{4,6})", text or "")
    return m.group(1) if m else None


def render_reply(label, name, order=None):
    first = (name or "there").split()[0]
    return REPLIES[label].format(first=first, order=f" (#{order})" if order else "")


def make_email(rng):
    name = rng.choice(NAMES)
    first = name.split()[0]
    o, n = rng.randint(10000, 99999), rng.randint(3, 12)
    roll = rng.random()
    if roll < 0.09:
        subject, body, label = rng.choice(TRICKY)
        body = f"{rng.choice(GREETS)}\n\n{body}\n\nThanks,\n{first}"
    elif roll < 0.20:
        label = "escalate"
        subject, body = rng.choice(ESCALATE)
        body = f"{body}\n\n{first}"
    else:
        label = rng.choice([l for l in SPEC])
        s = SPEC[label]
        subject = rng.choice(s["subjects"])
        opener = f"I ordered a {rng.choice(PRODUCTS)} (order #{o}). " if s["orders"] else ""
        body = f"{rng.choice(GREETS)}\n\n{opener}{rng.choice(s['reasons'])} {rng.choice(s['asks'])}\n\nThanks,\n{first}"
    fill = lambda t: t.replace("{o}", str(o)).replace("{n}", str(n))
    handle = name.lower().replace(" ", ".").replace("'", "")
    return dict(sender=f"{handle}@example.com", name=name, subject=fill(subject), body=fill(body), truth_label=label)
