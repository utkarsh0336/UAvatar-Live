"""Numbers, units, prices, times, codes and addresses of a Spanish or Hebrew sentence in words of that language (backend/uav_backend/speakable.py), and English and Hindi as before.

Written by the AI, read by nobody who speaks the two languages. No voice takes part: how it sounds is another question."""
import json
import re
import unittest
from pathlib import Path

from tests import manner_off
from uav_backend import language, manner
from uav_backend.brain import spoken
from uav_backend.speakable import figures, speakable

ES = """Puede llamar al +34 912 345 678. = Puede llamar al más tres cuatro nueve uno dos tres cuatro cinco seis siete ocho.
El correo es ventas@empresa.com. = El correo es ventas arroba empresa punto com.
Mide 10x20 cm y pesa 1.5 kg. = Mide diez por veinte centímetros y pesa uno coma cinco kilogramos.
Brisk Flow viene en 5 ml, 10 ml y 20 ml. = Brisk Flow viene en cinco mililitros, diez mililitros y veinte mililitros.
La aguja es de 22G. = La aguja es de calibre veintidós.
El código es NV-2040B. = El código es N V, dos cero cuatro cero B.
Son 21 cajas y 1 informe. = Son veintiuna cajas y un informe.
Hay 200 personas y 31 días. = Hay doscientas personas y treinta y un días.
Dura 3 años. = Dura tres años.
Nos vemos a las 10:30. = Nos vemos a las diez y media.
Empieza a la 1:15 y acaba a las 16:20. = Empieza a la una y cuarto y acaba a las dieciséis y veinte.
Es el 0.9 % de 1,000 unidades. = Es el cero coma nueve por ciento de mil unidades.
Cuesta 1 €. = Cuesta un euro.
Son 250 €. = Son doscientos cincuenta euros.
Entre 3-5 días. = Entre tres a cinco días.
En 2027 somos 1,234,567. = En dos mil veintisiete somos un millón doscientos treinta y cuatro mil quinientos sesenta y siete.
Guárdelo entre -5 °C y 1 °C. = Guárdelo entre menos cinco grados y un grado.
Mide 1.500 mm. = Mide uno punto cinco cero cero milímetros.
Pesa 1,5 kg. = Pesa uno coma cinco kilogramos.
Está abierto 24/7. = Está abierto veinticuatro siete.
Sí, son 15. = Sí, son quince.
Vale, son muchas cosas a la vez. = Vale, son muchas cosas a la vez.
Esa parte vale mucho para usted. = Esa parte vale mucho para usted."""
HE = """אפשר להתקשר ל-+972 3 123 4567. = אפשר להתקשר לפלוס תשע שבע שתיים שלוש אחת שתיים שלוש ארבע חמש שש שבע.
יש 3 גדלים: 5 ml, 10 ml ו-20 ml. = יש שלושה גדלים: חמישה מיליליטר, עשרה מיליליטר ועשרים מיליליטר.
נשארו 3 ימים ו-2 שעות. = נשארו שלושה ימים ושתי שעות.
יש לך יום אחד או 1 יום. = יש לך יום אחד או יום אחד.
זה מחזיק 3 שנים. = זה מחזיק שלוש שנים.
ניפגש ב-10:30. = ניפגש בעשר וחצי.
עד 16:45 או 9:20. = עד שש עשרה ארבעים וחמש או תשע ועשרים.
יש 15 דוחות ו-25 דקות. = יש חמישה עשר דוחות ועשרים וחמש דקות.
בשנת 2027 היו 1,250 אנשים. = בשנת אלפיים עשרים ושבע היו אלף מאתיים וחמישים אנשים.
זה 0.9% מהכמות, לא 10%. = זה אפס נקודה תשע אחוז מהכמות, לא עשרה אחוזים.
המחט היא 22G. = המחט היא עשרים ושתיים גייג'.
הקוד הוא NV-2040B. = הקוד הוא N V, שתיים אפס ארבע אפס B.
המייל הוא sales@firm.com. = המייל הוא sales שטרודל firm נקודה com.
זה עולה 2 ₪ או 100 ₪. = זה עולה שני שקלים או מאה שקלים.
כן, יוצא 15. = כן, יוצא חמש עשרה.
תוך 3-5 ימים. = תוך שלושה עד חמישה ימים.
הגודל 10x20 cm. = הגודל עשר על עשרים סנטימטר.
5,000 יחידות. = חמשת אלפים יחידות."""


class Figures(unittest.TestCase):
    def test_in_words_of_the_same_language(self):
        for tongue, rows in (("es", ES), ("he", HE)):
            for row in rows.splitlines():
                written, said = row.split(" = ")
                with self.subTest(written):
                    self.assertEqual(said, figures(written, tongue))
                    self.assertEqual(said, speakable(written, tongue))
                    self.assertEqual(said, speakable(spoken(written, tongue)))  # the way through the core
                    self.assertEqual(said, speakable(said))  # twice changes nothing, and nothing of it is read as Hindi

    def test_every_number_once(self):
        """No two numbers sound alike, and none is left in figures."""
        for tongue in ("es", "he"):
            said = [figures(f"{n:,}", tongue) for n in (*range(0, 1200), *range(1200, 20000, 37), *range(20000, 3_000_000, 9973))]
            self.assertEqual(len(said), len(set(said)))
            self.assertFalse([x for x in said if re.search(r"\d", x)])

    def test_names_stay(self):
        for tongue, line in (("es", "El B4 y el COVID-19 no cambian."), ("he", "ה-B4 לא משתנה.")):
            self.assertEqual(line, figures(line, tongue))


class AsBefore(unittest.TestCase):
    def test_what_he_says_himself_is_never_read_as_hindi(self):
        for of in (*manner.SAY["say"].values(), *manner.SAY["child"].values(), *({k: [v] for k, v in of.items()} for of in manner.SAY["lines"].values())):
            for tongue in ("es", "he"):
                for way in of.get(tongue, ()):
                    line = manner.fill(way, {"n": "x"})
                    with self.subTest(line):
                        self.assertEqual(line, speakable(line))

    def test_english_and_hindi_with_words_that_look_spanish(self):
        for line in ("My son needs 10 ml.", "Solo pack, 5 ml.", "Las Vegas to Delhi, 3 days.", "Order 3 din late hai.", "De do 5 pieces.", "Main 5 boxes le lo.", "La Roche 10 ml"):
            self.assertNotRegex(speakable(line), "(?i)cinco|diez|tres|mililitro")
            self.assertEqual(speakable(line, "en"), speakable(line))

    def test_single_use_in_a_hindi_sentence_stays_english(self):
        self.assertEqual("यह एक single-use device है.", speakable("Yeh ek single-use device hai."))
        self.assertEqual("उसे बताइए.", speakable("Use bataiye."))

    def test_english_cards_are_said_as_before(self):
        """`spoken` asks for the language of a line: for an English card the answer must never be Spanish."""
        for pack in manner_off.packs():
            for card in pack.cards:
                self.assertNotIn(language.kind(card.say)[:2], ("es", "he"), card.say)


if __name__ == "__main__":
    unittest.main()
