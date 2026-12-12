import tkinter as tk
import unittest
from unittest.mock import patch
from helper_app import HelperApp


class GuiTests(unittest.TestCase):
    def setUp(self):
        self.root=tk.Tk()
        self.root.withdraw()

    def tearDown(self):
        self.root.destroy()

    @patch('helper_app.keyring.get_password',return_value=None)
    def test_unpaired_never_starts_processing(self,mock):
        app=HelperApp(self.root)
        self.assertEqual(str(app.start_button['state']),'disabled')
        self.assertIsNone(app.thread)
        app.start()
        self.assertIsNone(app.thread)

    @patch('helper_app.keyring.get_password',return_value='fictional-device-token')
    def test_saved_pairing_requires_explicit_start(self,mock):
        app=HelperApp(self.root)
        self.assertEqual(str(app.start_button['state']),'normal')
        self.assertIsNone(app.thread)
        self.assertIn('not processing',app.account['text'])


if __name__=='__main__':unittest.main()
