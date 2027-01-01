"""Short US English lines for the Zodory app. They live on the server, so a line can be corrected
without a new app version. Rules: say what to notice or try, never promise an event, never frighten,
nothing about health, law or money as advice."""

SUN = {
    "Aries": "Direct, quick and brave. You start what others only talk about.",
    "Taurus": "Steady, warm and hard to rush. People relax around you.",
    "Gemini": "Curious, funny and fast. You make any room more interesting.",
    "Cancer": "Tender on the inside, tough about the people you love.",
    "Leo": "Warm, proud and loyal. People feel braver when you walk in.",
    "Virgo": "Sharp-eyed and kind. You show love by making things better.",
    "Libra": "Fair, charming and tuned in. You feel it when a room is off.",
    "Scorpio": "Deep, private and all in. You notice what others hide.",
    "Sagittarius": "Honest, restless and hopeful. You always see a bigger map.",
    "Capricorn": "Patient, dry-humored and built for the long climb.",
    "Aquarius": "Original, friendly and a little ahead of everyone else.",
    "Pisces": "Gentle, imaginative and open. You feel more than you say.",
}
MOON = {
    "Aries": "Feelings arrive fast and leave fast. You need room to react.",
    "Taurus": "You calm down with good food, soft things and the same few people.",
    "Gemini": "You feel better once you have talked it through.",
    "Cancer": "Home and family set your mood more than you admit.",
    "Leo": "You need to feel appreciated, and you give it back twice.",
    "Virgo": "When you worry, you tidy, plan or fix something.",
    "Libra": "Arguments drain you. Peace at home fills you up.",
    "Scorpio": "You feel everything fully and tell almost no one.",
    "Sagittarius": "You need air, jokes and something to look forward to.",
    "Capricorn": "You stay calm in a storm and feel it later, alone.",
    "Aquarius": "You step back to understand what you feel.",
    "Pisces": "You pick up other people's moods. Quiet time brings you back.",
}
RISING = {
    "Aries": "People meet your energy first.",
    "Taurus": "People meet your calm first.",
    "Gemini": "People meet your quick mind first.",
    "Cancer": "People meet your kindness first.",
    "Leo": "People meet your confidence first.",
    "Virgo": "People meet your careful side first.",
    "Libra": "People meet your charm first.",
    "Scorpio": "People meet your intensity first.",
    "Sagittarius": "People meet your humor first.",
    "Capricorn": "People meet your serious side first.",
    "Aquarius": "People meet your independence first.",
    "Pisces": "People meet your softness first.",
}

# The house of the year (annual profection): title, what it is about.
YEAR = {
    1: ("A year about you", "A fresh start. Your looks, your body and how you want to be seen."),
    2: ("A year of what you own", "Earning, spending and learning what you are worth."),
    3: ("A year of talk and short trips", "Messages, siblings, neighbors and new skills."),
    4: ("A year of home and roots", "Family, moving, and where you feel you belong."),
    5: ("A year of love and play", "Romance, fun, children and things you create."),
    6: ("A year of daily work", "Habits, routines and getting your days in order."),
    7: ("A year of close people", "Partners, best friends and the promises between you."),
    8: ("A year of deep change", "Trust, shared money and letting something old go."),
    9: ("A year of wider horizons", "Travel, study and a belief that is changing."),
    10: ("A year in public", "Career, reputation and being seen for your work."),
    11: ("A year of friends and hopes", "Groups, new circles and long-held wishes."),
    12: ("A year of rest and endings", "Quiet, sleep, closure and an inner reset."),
}

# The Moon passing through a house of the chart: (while it grows, while it shrinks).
MOON_HOUSE = {
    1: (("You set the tone today.", "Say what you want before someone else decides for you."),
        ("Drop the act for a day.", "Wear the easy thing, answer the honest way.")),
    2: (("Choose quality over more.", "One good thing beats three quick buys."),
        ("Look at what you already have.", "You may need less than you think.")),
    3: (("Send the message.", "The short, plain version is the best one."),
        ("Listen one minute longer.", "The real point comes after the small talk.")),
    4: (("Make home feel good.", "Cook, call family, change one corner."),
        ("Stay in without guilt.", "Your battery fills at home right now.")),
    5: (("Do one thing just for fun.", "Flirt, draw, dance. It does not need a reason."),
        ("Keep it light.", "Not every feeling needs a decision today.")),
    6: (("Fix the small thing that bugs you.", "Ten minutes now saves a week of sighing."),
        ("Cross one thing off, then stop.", "Done is better than perfect today.")),
    7: (("Go first with someone close.", "Ask the question. They were waiting for it."),
        ("Let the other person be right once.", "It costs little and opens a lot.")),
    8: (("Tell one person the real story.", "The right one will not flinch."),
        ("Let go of a small grudge.", "It has been heavier than it looks.")),
    9: (("Say yes to something new.", "A place, a book, a person from another world."),
        ("Change your mind out loud.", "It is a strength, not a loss.")),
    10: (("Let your work be seen.", "Show it before it feels ready."),
         ("Do less, but do it well.", "People notice care more than speed.")),
    11: (("Text the group.", "You are the one who gets everyone together."),
         ("Pick your people.", "One real friend beats a loud room tonight.")),
    12: (("Leave space in your day.", "A good idea needs quiet to reach you."),
         ("Rest before you have to.", "An early night fixes more than a late talk.")),
}
HOUSE = {1: "yourself", 2: "money and worth", 3: "talk and learning", 4: "home and family", 5: "love and fun",
         6: "daily work", 7: "close relationships", 8: "trust and change", 9: "travel and beliefs",
         10: "career", 11: "friends and hopes", 12: "rest and quiet"}

# What a planet in the sky brings, by the way it touches the chart.
SKY = {
    "Sun": ("puts a light on", "makes it easy to show", "asks for more honesty about"),
    "Moon": ("wakes up", "is gentle with", "stirs up"),
    "Mercury": ("gives words to", "helps you explain", "makes it easy to misread"),
    "Venus": ("brings warmth to", "smooths", "makes you want too much from"),
    "Mars": ("fires up", "gives a push to", "puts pressure on"),
    "Jupiter": ("opens up", "brings luck to", "makes you overdo"),
    "Saturn": ("gets serious about", "steadies", "tests"),
    "Uranus": ("shakes up", "freshens", "unsettles"),
    "Neptune": ("softens", "brings dreams to", "blurs"),
    "Pluto": ("goes deep into", "strengthens", "digs into"),
}
POINT = {
    "Sun": "your confidence", "Moon": "your feelings", "Mercury": "the way you talk", "Venus": "the way you love",
    "Mars": "your drive", "Rising": "the way people see you", "Midheaven": "your work life",
}
TRY = {
    "conjunction": "It starts something, so notice what comes up.",
    "trine": "Use it: this is the easy kind of help.",
    "sextile": "A small step is enough to make it work.",
    "square": "Slow down once before you answer.",
    "opposition": "Someone else may show you the other side.",
}

ELEMENT_PAIR = {
    ("Fire", "Fire"): ("Two sparks, one room.", "You push each other to go for it. Take turns being the star."),
    ("Earth", "Earth"): ("Slow, solid, still here.", "You trust actions over words. Plan something silly now and then."),
    ("Air", "Air"): ("The talk never ends.", "Ideas and jokes come easily. Say the feelings out loud too."),
    ("Water", "Water"): ("You just know.", "You read each other without words. Come up for air sometimes."),
    ("Air", "Fire"): ("One has the idea, one lights it.", "Together you get people moving. Finish what you start."),
    ("Earth", "Water"): ("Soft and steady.", "One holds, one feels. You make each other safe."),
    ("Earth", "Fire"): ("Fast meets careful.", "One wants to go, one wants a plan. You need both."),
    ("Fire", "Water"): ("Big feelings, both ways.", "One says it, one feels it. Be gentle with the timing."),
    ("Air", "Earth"): ("Head in the clouds, feet on the ground.", "One dreams it up, one makes it real."),
    ("Air", "Water"): ("Words meet feelings.", "One explains, one senses. Ask before you guess."),
}
SIDE = {"heart": "Heart", "talk": "Talk", "spark": "Spark", "lasting": "Staying power"}
SIDE_BEST = {
    "heart": "Your strongest side is heart: you feel at home with each other.",
    "talk": "Your strongest side is talk: you get each other's point fast.",
    "spark": "Your strongest side is spark: there is a pull, and you both notice it.",
    "lasting": "Your strongest side is staying power: you can count on each other.",
}
SIDE_CARE = {
    "heart": "Give more care to feelings: ask how the day was, and wait for the answer.",
    "talk": "Give more care to talk: say it plainly, a hint gets lost.",
    "spark": "Give more care to fun: do something new together soon.",
    "lasting": "Give more care to the long run: keep the small promises.",
}
SYNASTRY = {
    "conjunction": "sit side by side", "trine": "get along with ease", "sextile": "help each other",
    "square": "rub against each other", "opposition": "pull from opposite ends",
}


# The small thing of the day, by the sign of the Moon. Two minutes at most, free, safe for anybody.
TASK = {
    "Aries": ("Start the thing you keep putting off. Two minutes is enough.", "Say one thing straight that you would usually soften.",
              "Move your body for the length of one song."),
    "Taurus": ("Eat one thing slowly, without your phone.", "Put one corner of your room back in order.",
               "Go outside and notice one thing you can smell."),
    "Gemini": ("Text someone a question you really want the answer to.", "Learn one new word and use it today.",
               "Tell someone the funniest part of your day."),
    "Cancer": ("Call or text someone who feels like home.", "Make your bed or your couch a little softer tonight.",
               "Look at one old photo and smile at it."),
    "Leo": ("Give someone a compliment out loud.", "Wear one thing you love, for no reason.",
            "Write down one thing you did well this week."),
    "Virgo": ("Finish one tiny task you have been stepping around.", "Clear ten old photos or emails.",
              "Write down the one thing that matters most tomorrow."),
    "Libra": ("Send a thank-you you still owe someone.", "Make one thing near you look nicer.",
              "Ask someone for their side, and just listen."),
    "Scorpio": ("Write one honest sentence that nobody else will read.", "Say no to one small thing you do not want.",
                "Ask someone you trust how they really are."),
    "Sagittarius": ("Take a street you never take.", "Look up one place you want to see.",
                    "Say yes to something small and new."),
    "Capricorn": ("Do the dull thing first, then enjoy the rest.", "Write down one goal in seven words.",
                  "Put your phone away ten minutes before sleep."),
    "Aquarius": ("Ask a friend what they are excited about.", "Do one everyday thing in a different order.",
                 "Share an idea you have been keeping to yourself."),
    "Pisces": ("Listen to one song with your eyes closed.", "Write down a dream, or a daydream.",
               "Do something kind and tell nobody."),
}
