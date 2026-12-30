"""The two or three days the Moon stays in one sign, read from the user's own Moon sign. Fixed texts, no AI."""
from __future__ import annotations

from datetime import date, timedelta

from modules.payments.baby_kundali_evidence import chandra_house

# House of the moving Moon from the birth Moon -> two variants, used in turn from month to month.
TEXTS = {
    1: [("You notice your own needs more now. Do one thing only for yourself.",
         "इन दिनों अपनी ज़रूरतें ज़्यादा महसूस होंगी। एक काम सिर्फ़ अपने लिए करें।"),
        ("People find you easy to talk to these days. Meet someone you have been putting off.",
         "इन दिनों लोग आपसे खुलकर बात करेंगे। जिनसे मिलना टल रहा है, उनसे मिल लें।")],
    2: [("Watch small spending and quick words. Both are easier to hold than to take back.",
         "छोटे ख़र्च और जल्दी में कही बात पर ध्यान दें। बाद में लौटाना मुश्किल होता है।"),
        ("Good days to put papers and accounts in order. Leave big buying for later.",
         "काग़ज़ और हिसाब ठीक करने के अच्छे दिन हैं। बड़ी ख़रीदारी बाद में करें।")],
    3: [("You have more push than usual. Make the call or send the message you were waiting on.",
         "इन दिनों हिम्मत ज़्यादा है। जो फ़ोन या संदेश रुका है, वो कर दें।"),
        ("Short trips and talks go well. Start with the smallest pending task.",
         "छोटी यात्रा और बातचीत अच्छी रहेगी। सबसे छोटे रुके काम से शुरू करें।")],
    4: [("You may want to stay home more. Keep the evenings light and sleep on time.",
         "घर पर रहने का मन ज़्यादा होगा। शामें हल्की रखें और समय पर सोएँ।"),
        ("Home matters can take more of your energy. Settle one, not all of them.",
         "घर की बातें ज़्यादा ताक़त ले सकती हैं। एक सुलझाएँ, सब नहीं।")],
    5: [("Your mind runs in many directions. Write the idea down before you act on it.",
         "मन कई तरफ़ दौड़ेगा। कुछ करने से पहले विचार लिख लें।"),
        ("You feel things more deeply now. Enjoy music, children or a hobby, and decide later.",
         "भावनाएँ गहरी रहेंगी। संगीत, बच्चों या शौक़ को समय दें, फ़ैसला बाद में करें।")],
    6: [("You can finish what was stuck. Take the hardest task first.",
         "अटका काम अब पूरा हो सकता है। सबसे कठिन काम पहले लें।"),
        ("Good days to fix a routine. Begin with food or sleep.",
         "दिनचर्या ठीक करने के अच्छे दिन हैं। खाने या नींद से शुरू करें।")],
    7: [("Time with one close person does you good. Ask, and listen till the end.",
         "किसी एक अपने के साथ समय अच्छा रहेगा। पूछें, और अंत तक सुनें।"),
        ("Working with someone goes better than working alone these days.",
         "इन दिनों अकेले से ज़्यादा किसी के साथ मिलकर काम अच्छा चलेगा।")],
    8: [("Go at a slower pace. Check details twice and leave new promises for later.",
         "रफ़्तार थोड़ी धीमी रखें। हर बात दो बार देखें और नए वादे बाद में करें।"),
        ("You may feel tired without a clear reason. Do less, and do it well.",
         "बिना साफ़ वजह थकान लग सकती है। कम करें, पर अच्छे से करें।")],
    9: [("Good days to learn something or ask an elder. One good answer is near.",
         "कुछ सीखने या किसी बड़े से पूछने के अच्छे दिन हैं। एक अच्छा जवाब मिल सकता है।"),
        ("Results may come a little late. Keep going, and visit a place that calms you.",
         "नतीजे थोड़ी देर से आ सकते हैं। लगे रहें, और किसी शांत जगह हो आएँ।")],
    10: [("Your work is seen now. Finish one thing others can see.",
          "इन दिनों आपका काम दिखेगा। एक ऐसा काम पूरा करें जो सबको नज़र आए।"),
         ("Good days to talk about work or ask for what you need.",
          "काम की बात करने या जो चाहिए वो माँगने के अच्छे दिन हैं।")],
    11: [("Friends and contacts can help. Tell one of them what you are looking for.",
          "दोस्त और जान-पहचान काम आ सकते हैं। एक को बताएँ कि आप क्या ढूँढ रहे हैं।"),
         ("Your mood is lighter and plans move. Take the next step on one wish.",
          "मन हल्का रहेगा और योजनाएँ आगे बढ़ेंगी। एक इच्छा पर अगला क़दम लें।")],
    12: [("You need rest more than plans. Keep one evening free.",
          "अभी योजना से ज़्यादा आराम चाहिए। एक शाम ख़ाली रखें।"),
         ("Money and energy go out quickly these days. Close old things before opening new ones.",
          "इन दिनों पैसा और ताक़त जल्दी ख़र्च होते हैं। नया शुरू करने से पहले पुराना पूरा करें।")],
}


def moon_days(birth_sign: int, today: date, moon_fn) -> dict:
    """The text for the Moon's sign today and the day it moves on. `moon_fn(day)` gives (sign, nakshatra)."""
    sign = moon_fn(today)[0]
    changes = today + timedelta(days=1)
    while moon_fn(changes)[0] == sign:
        changes += timedelta(days=1)
    text = TEXTS[chandra_house(birth_sign, sign)][(today.year * 12 + today.month) % 2]
    return {"text": dict(zip(("en", "hi"), text)), "changes": changes.isoformat()}
