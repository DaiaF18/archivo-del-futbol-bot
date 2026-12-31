import unittest

import bot_futbol_tarjetas as cards
import bot_futbol_reels as reels


class ArchivoDelFutbolTests(unittest.TestCase):
    def test_pick_next_content_mode_90_10_ratio(self):
        self.assertEqual(cards.pick_next_content_mode({"published": []}, "auto"), "historia")
        eight_hist = [{"content_mode": "historia"} for _ in range(8)]
        self.assertEqual(cards.pick_next_content_mode({"published": eight_hist}, "auto"), "historia")
        nine_hist = [{"content_mode": "historia"} for _ in range(9)]
        self.assertEqual(cards.pick_next_content_mode({"published": nine_hist}, "auto"), "noticias")
        after_news = nine_hist + [{"content_mode": "noticias"}]
        self.assertEqual(cards.pick_next_content_mode({"published": after_news}, "auto"), "historia")
        self.assertEqual(cards.pick_next_content_mode({"published": []}, "noticias"), "noticias")

    def test_pick_unused_historical_story_avoids_history(self):
        first = cards.HISTORICAL_ARCHIVE[0]["topic_key"]
        story = cards.pick_unused_historical_story({"published": [{"topic_key": first}]})
        self.assertNotEqual(story["topic_key"], first)

    def test_build_card_html_uses_green_gold_identity_and_ai_badge_only_when_requested(self):
        decision = {
            "section": "ARCHIVO HISTÓRICO",
            "tag_top_left": "RÍO DE JANEIRO · 1950",
            "headline": "El Maracanazo",
            "card_lines": ["EL MARACANAZO", "SILENCIO TOTAL"],
            "accent_line_index": 1,
        }
        html_real = cards.build_card_html(decision, "main.jpg", is_breaking=False, is_ai_recreation=False)
        self.assertIn("#0B2218", html_real)
        self.assertIn("#F2C94C", html_real)
        self.assertIn("ARCHIVO DEL FÚTBOL", html_real)
        self.assertNotIn("RECREACIÓN CON IA", html_real)

        html_ai = cards.build_card_html(decision, "main.jpg", is_breaking=False, is_ai_recreation=True)
        self.assertIn("RECREACIÓN CON IA", html_ai)

    def test_align_beats_to_timings_spans_full_duration(self):
        beats = [{"text": "Uno dos tres"}, {"text": "Cuatro cinco seis"}]
        timings = [
            {"text": "Uno", "start": 0.0, "end": 0.5},
            {"text": "dos", "start": 0.5, "end": 1.0},
            {"text": "tres", "start": 1.0, "end": 1.5},
            {"text": "Cuatro", "start": 1.6, "end": 2.0},
            {"text": "cinco", "start": 2.0, "end": 2.5},
            {"text": "seis", "start": 2.5, "end": 3.0},
        ]
        aligned = reels.align_beats_to_timings(beats, timings, 4.0)
        self.assertEqual(aligned[0]["start_sec"], 0.0)
        self.assertEqual(aligned[-1]["end_sec"], 4.0)
        self.assertGreaterEqual(aligned[1]["start_sec"], aligned[0]["end_sec"])


if __name__ == "__main__":
    unittest.main()
