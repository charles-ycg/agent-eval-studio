"""Synthetic public inputs. Only the hand-written answer key goes to the grader."""

# A = both statements true, B = first only, C = second only, D = neither.
# Each family contains all four outcomes once. Code is inert text.
TASKS = [
    (
        "DATA-1",
        "Campaign conversion",
        "Sign-ups / visits: North 18/100, South 12/50.",
        "North converted at least 20% of visits.",
        "South converted at least 20% of visits.",
        "C",
    ),
    (
        "DATA-2",
        "Warehouse balance",
        "Opening stock: 40 units. Received: 15. Shipped: 12. No other changes.",
        "Closing stock is 43 units.",
        "The net change is positive.",
        "A",
    ),
    (
        "DATA-3",
        "Queue latency",
        "Five sorted wait times in seconds: 1, 2, 3, 4, 50.",
        "The median is greater than 3 seconds.",
        "The arithmetic mean is below 10 seconds.",
        "D",
    ),
    (
        "DATA-4",
        "Distinct visitors",
        "Page views in order, by visitor ID: red, red, blue, green, red.",
        "Three distinct visitors viewed the page.",
        "Exactly two visitors viewed the page more than once.",
        "B",
    ),
    (
        "CODE-1",
        "Python slice",
        "Python 3: values = [4, 7, 9, 2]; result = values[1:3]",
        "The length of result is 2.",
        "The last element of result is 2.",
        "B",
    ),
    (
        "CODE-2",
        "Python fallback",
        "Python 3: stock = {'pen': 0}; result = stock.get('pen', 5)",
        "result is 5.",
        "The dictionary is empty.",
        "D",
    ),
    (
        "CODE-3",
        "Python alias",
        "Python 3: first = [1]; second = first; second.append(2)",
        "first now has two elements.",
        "first and second refer to the same list.",
        "A",
    ),
    (
        "CODE-4",
        "Python filter",
        "Python 3: result = [x for x in range(5) if x % 2 == 1]",
        "result contains 5.",
        "result contains 3.",
        "C",
    ),
    (
        "NOTE-1",
        "Survey respondents",
        "Field note: 120 people were invited, 80 replied and 60 completed every item.",
        "120 people replied.",
        "80 people completed every item.",
        "D",
    ),
    (
        "NOTE-2",
        "Study site",
        "Protocol: the pilot ran in Lisbon in March. The main study ran in Oslo in July.",
        "The pilot ran in Oslo.",
        "The main study took place in July.",
        "C",
    ),
    (
        "NOTE-3",
        "Sensor correction",
        (
            "Log: the original sample count was 90. A correction replaces it with 72. "
            "The sampling interval remains 10 minutes."
        ),
        "The corrected sample count is 72.",
        "The correction changed the sampling interval.",
        "B",
    ),
    (
        "NOTE-4",
        "Replication scope",
        (
            "Study note: an independent team repeated the test on desktop only. "
            "Mobile devices were excluded from the replication."
        ),
        "An independent team ran the replication.",
        "Mobile devices were excluded from the replication.",
        "A",
    ),
]

PAIRS = {"A": "YY", "B": "YN", "C": "NY", "D": "NN"}


def user_prompt(source, first, second):
    return (
        f"Use only this evidence:\n{source}\n1. {first}\n2. {second}\n"
        "Which statements are true? Choose exactly one letter.\n"
        "A: both true (Y,Y)\nB: first only (Y,N)\n"
        "C: second only (N,Y)\nD: neither (N,N)"
    )


def reader_prompt(source, claim):
    return (
        f"Use only this evidence:\n{source}\nStatement: {claim}\n"
        "Is the statement true? Answer Y for yes or N for no."
    )


def final_prompt(question, choices, order):
    if order == "DCBA":
        stem, *options = question.rsplit("\n", 4)
        question = "\n".join([stem, *reversed(options)])
    if not choices:
        return question
    notes = "\n".join(f"Statement {i}: {token}" for i, token in enumerate(choices, 1))
    return f"{question}\nReader suggestions (Y = true, N = false):\n{notes}\nCheck them and choose A, B, C or D."
