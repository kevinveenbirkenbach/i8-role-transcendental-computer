import base64
import struct
from unittest import TestCase, main, mock

import drawing
from browser import PageError

SIZE = (640, 360)


def png(more):
    head = drawing.PNG + bytes(8) + struct.pack(">II", *SIZE)
    return drawing.START + base64.b64encode(head + more).decode()


class TestSteady(TestCase):
    def test_a_part_missing_in_one_drawing_stops_the_film_but_rounding_does_not(self):
        page, first, second = mock.Mock(), png(b"one"), png(b"two")
        for drawings, apart, good in (
            ([first, first], 255, True),
            ([first, second], 6, True),
            ([first, second], 90, False),
            ([second, first], 90, False),
        ):
            page.ask.side_effect = drawings
            with (
                self.subTest(drawings=drawings, apart=apart),
                mock.patch.object(drawing, "gap", return_value=apart),
            ):
                if good:
                    self.assertEqual(png(drawing.steady(page, 1, SIZE)[24:]), first)
                else:
                    self.assertRaises(PageError, drawing.steady, page, 1, SIZE)


class TestGap(TestCase):
    def test_a_comparison_without_a_number_is_no_yes(self):
        with mock.patch.object(drawing.subprocess, "run") as run:
            run.return_value.stdout = "frame:0\nlavfi.signalstats.YMAX=142\n"
            self.assertEqual(drawing.gap(b"one", b"two"), 142)
            run.return_value.stdout = ""
            self.assertRaises(PageError, drawing.gap, b"one", b"two")


if __name__ == "__main__":
    main()
