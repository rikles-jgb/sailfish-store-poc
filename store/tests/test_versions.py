from django.test import SimpleTestCase

from store.services.utils import compare_evr, rpmvercmp


class VersionComparisonTests(SimpleTestCase):
    def test_numeric_segments_are_not_compared_lexicographically(self):
        self.assertGreater(rpmvercmp("1.10", "1.9"), 0)
        self.assertLess(rpmvercmp("1.9", "1.10"), 0)

    def test_leading_zeroes_do_not_change_numeric_value(self):
        self.assertEqual(rpmvercmp("1.01", "1.1"), 0)

    def test_numeric_segments_are_newer_than_alphabetic_segments(self):
        self.assertGreater(rpmvercmp("1.1", "1.a"), 0)
        self.assertLess(rpmvercmp("1.a", "1.1"), 0)

    def test_tilde_marks_a_prerelease(self):
        self.assertLess(rpmvercmp("1.0~rc1", "1.0"), 0)

    def test_caret_marks_a_post_release_snapshot(self):
        self.assertGreater(rpmvercmp("1.0^git1", "1.0"), 0)

    def test_epoch_version_and_release_are_compared_in_order(self):
        self.assertGreater(compare_evr((1, "0", "1"), (0, "99", "99")), 0)
        self.assertLess(compare_evr((0, "1.0", "1"), (0, "1.0", "2")), 0)
        self.assertEqual(compare_evr((0, "1.0", "1"), (0, "1.0", "1")), 0)
