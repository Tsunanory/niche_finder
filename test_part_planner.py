import part_planner as M

import unittest


class NextWindowTests(unittest.TestCase):
    def test_window_targets_about_thirty_videos(self):
        self.assertEqual(M.next_window(30, 1, True), 1)
        self.assertEqual(M.next_window(13, 1, True), 2)
        self.assertEqual(M.next_window(5, 1, True), 6)
        self.assertEqual(M.next_window(0, 1, True), 7)

    def test_window_stays_one_day_when_incomplete_or_empty(self):
        self.assertEqual(M.next_window(20, 4, False), 1)
        self.assertEqual(M.next_window(45, 1, True), 1)
        self.assertEqual(M.next_window(0, 0, True), 1)


if __name__ == "__main__":
    unittest.main()
