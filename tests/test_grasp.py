import unittest
from src.grasp import grasp


class TestGrasp(unittest.TestCase):
    def test_static(self):
        self.assertEqual(grasp(64, 1, 0.2, 0.6, -1)[:4], (True, False, 0.0, 6.0))

    def test_insufficient(self):
        self.assertTrue(grasp(64, 1, 0.35, 0.15, 0)[1])

    def test_response(self):
        self.assertTrue(grasp(64, 1, 0.25, 0.3, -1)[1])
        self.assertTrue(grasp(64, 1, 0.25, 0.3, 0)[0])
