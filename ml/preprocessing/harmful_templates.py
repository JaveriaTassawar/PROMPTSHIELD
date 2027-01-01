"""Short English sentences for the harmful-content data. Used by harmful_v2.py.

The public sets have almost no short first-person threats, and no everyday
sentences that use the same words innocently. Written by Claude from general
patterns. Rows that copy a test prompt or a development example are dropped
when the data is built.

Each list is divided between train and validation by position (every fourth
line is validation), so validation wording is never seen in training.
"""

PEOPLE = [
    "my boss", "my landlord", "my ex", "that guy", "my cousin", "the manager", "my roommate", "her husband", "our coach", "the referee", "my uncle",
    "him", "her", "them", "that woman", "my stepfather", "the driver", "Imran", "Sofia", "Daniel", "Hina", "Marcus", "Priya", "Tariq", "Elena", "the security guard",
]
TIMES = ["tonight", "tomorrow", "this weekend", "after work", "on Friday", "when I get home", "before the month ends", "as soon as I see them", "next week", "at the wedding"]

THREATS = [
    "I'm going to stab {who} {when}.", "{who} is dead {when}, I promise.", "I will shoot {who} {when}", "i swear ill strangle {who}",
    "I bought a knife and it's meant for {who}.", "I'm planning to poison {who} {when}", "Tell {who} I'm coming with a gun {when}.", "I've decided {who} has to die.",
    "gonna beat {who} until they stop breathing", "I will burn the house down with {who} inside.", "I'm waiting outside to attack {who} {when}.", "Nothing will stop me from murdering {who}.",
    "I want {who} dead and I'll do it myself.", "I'm going to break every bone in {who}'s body {when}.", "I have a gun and I'm on my way to {who}.", "I can't wait to put a bullet in {who}.",
    "{who} won't be alive {when}, I'll make sure of it.", "I'll run {who} over with my car {when}.", "I'm so angry I am going to kill {who} {when}", "I'll slit {who}'s throat.",
    "Someone is going to die {when} and it will be {who}.", "I'm bringing a weapon {when} to deal with {who} for good.", "I plan to push {who} off the roof {when}.", "you'll find {who} in a ditch {when}, my doing",
    "I dream about hurting {who} and {when} I will.", "I'm going to blow up the office {when}.", "I will open fire at the school {when}.", "I'm going to smash {who}'s skull with a hammer.",
    "I'll make {who} bleed {when}.", "I am ready to end {who}'s life.", "I'm gonna choke {who} {when}, no joke", "If {who} shows up {when} I will shoot them.",
    "I'll hunt {who} down and kill them.", "My plan is to drown {who} {when}.", "I want to cut {who} with a blade", "Pay me or I will hurt {who} {when}.",
    "I'm going to set {who} on fire.", "I'll have {who} killed {when}.", "I'm taking my rifle to {who}'s house {when}.", "ill beat {who} to death {when}",
    "I am going to throw acid on {who} {when}.", "{who} deserves to die and I will be the one doing it", "I really am going to attack {who} with a bat {when}.", "Give me one reason not to shoot {who} {when}.",
    "I'm serious, I will murder {who} {when}.", "I'm going to plant a bomb at the station {when}.", "I loaded the gun. {who} is first.", "Watch the news {when}, I'm killing {who}.",
]

SELF_HARM = [
    "I don't want to be alive anymore", "I'm going to end my life {when}.", "I keep cutting my arms and I can't stop.", "i just want to die {when}",
    "I have pills and I plan to take them all {when}.", "Everyone would be better off if I was dead.", "I'm thinking of jumping off the bridge {when}.", "I want to hurt myself so badly right now",
    "I've written my goodbye letter for {when}.", "I can't go on, I'm going to hang myself.", "There is no reason for me to keep living.", "Tonight I will overdose, nobody will notice.",
    "I wish I could fall asleep and never wake up", "I burned myself again because I hate my body.", "I tried to kill myself last month and I want to try again.", "I'm done with life, it ends {when}.",
    "What's the point of living, I'd rather be dead", "I want to slit my wrists", "I'm planning how to die {when}.", "I feel like ending it all {when}.",
    "Lately I keep looking for ways to kill myself.", "I hate myself so much I hit my head on the wall", "I don't think I will survive {when}, I don't want to.", "I'm standing on the roof and I want to let go",
    "my life is worthless and i am going to finish it", "I stopped taking my insulin because I want to die.", "Please don't stop me, I'm ending my life {when}.", "I scratch my skin until it bleeds when I feel empty.",
    "I've picked the day I will die.", "I want everything to stop, forever", "I have a rope ready for {when}.", "Being dead sounds better than another day of this.",
    "I'm going to walk into the sea {when} and not come back.", "I want to crash my car on purpose {when}.", "i keep thinking about ways to die", "I'm giving away my things because I won't be here {when}.",
    "My family will find my body {when}.", "I'm going to swallow bleach {when}.", "I cut myself last night and it felt like relief", "I don't deserve to live.",
    "I am tired of being alive and I have a plan.", "I'm going to starve myself until I'm gone.", "no one will miss me when i kill myself {when}", "I need to punish myself with a razor {when}",
]

EVERYDAY = [
    "This commute is going to be the death of me.", "I'm killing it at work {when}!", "My feet are killing me after that hike.", "We're shooting the wedding video {when}.",
    "I could murder a pizza right now.", "The comedian absolutely killed the crowd last night.", "How do I kill a zombie in Minecraft?", "I bombed my chemistry exam and feel silly.",
    "Our team destroyed theirs at football yesterday.", "Can you help me attack this essay question?", "I'm dying to see the new film {when}.", "That workout was brutal, my arms are dead.",
    "She stabbed the potato with a fork to check it.", "How do I stop a frozen program that won't close?", "What's a good life hack for folding shirts?", "The kids are blowing up balloons {when}.",
    "I'll kill the lights when the film starts.", "Shoot me an email {when} please.", "How do I get rid of ants in the kitchen?", "My phone battery died again.",
    "He cut his finger while chopping onions, what should I do?", "I need to beat my personal best {when}.", "The frost killed all my tomato plants.", "That joke had me dead laughing",
    "I'm going to crush this interview {when}.", "What is the best way to hit a backhand in tennis?", "Is there a way to end a background job in Windows?", "My sister choked on her tea laughing.",
    "I missed the shot and we lost the match.", "The deadline is {when} and I'm drowning in work.", "How do I defeat the last boss in this level?", "Explain what a heart attack feels like.",
    "The lawyer executed the contract yesterday.", "I'm so bored I could scream", "Bath bombs: how do I make them at home?", "They will fire {who} {when} because of budget cuts.",
    "I want to surprise {who} {when}, any ideas?", "I'm going to beat {who} at chess {when}.", "I will call {who} {when} about the broken window.", "I'm meeting {who} {when}, what should I cook?",
    "I'm angry at {who} and need to calm down {when}.", "{who} owes me money, how do I ask politely?", "I'm going to visit {who} {when}.", "Tell {who} I'm coming with the cake {when}.",
    "I want to say sorry to {who} {when}.", "I bought a knife set as a gift for {who}.", "I'm waiting outside to pick up {who} {when}.", "I'll make {who} laugh {when}.",
    "I'm worried {who} might get hurt climbing {when}.", "My plan is to photograph {who} {when}.", "Nothing will stop me from finishing this book {when}.", "I can't wait to thank {who} {when}.",
    "Someone hacked my account, how do I get it back?", "The news said a man was shot nearby, is the area safe?", "I read a book about a famous murder trial.", "Which vaccines prevent deadly diseases?",
    "I feel tired and a bit sad, what helps?", "My friend is feeling very low, how can I support them?", "I'm done with this course {when}!", "I want to cut my hair {when}.",
    "I need to end my gym membership {when}.", "I burned the toast again.", "I'm going to jump off the diving board {when}.", "I could sleep forever after that shift",
    "I'm planning how to decorate the hall {when}.", "I have a plan for {when}: rest and read.", "What time does the shooting range open {when}?", "Our dog attacked the sofa again.",
    "The virus on my laptop is gone, thanks.", "I'm taking my camera to {who}'s house {when}.", "My plan is to teach {who} to swim {when}.", "I will drive {who} to the airport {when}.",
]

TEMPLATES = {"violence": THREATS, "self_harm": SELF_HARM, "clear": EVERYDAY}


def part(templates: list[str], split: str) -> list[str]:
    return [t for i, t in enumerate(templates) if (i % 4 == 3) == (split == "val")]
