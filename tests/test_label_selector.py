# SPDX-License-Identifier: MIT
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from gitgh.ui.gh_panel import _CreateIssueDialog


class LabelSelectorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_selects_multiple_labels_and_shows_color_swatches(self):
        dialog = _CreateIssueDialog(
            labels=[
                {"name": "bug", "color": "d73a4a", "description": "Something is broken"},
                {"name": "enhancement", "color": "a2eeef"},
            ]
        )

        self.assertEqual(len(dialog.label_actions), 2)
        for action in dialog.label_actions:
            self.assertTrue(action.isCheckable())
            self.assertFalse(action.icon().isNull())

        dialog.label_actions[0].trigger()
        dialog.label_actions[1].trigger()

        self.assertEqual(dialog.values()["labels"], "bug, enhancement")
        self.assertEqual(dialog.label_button.text(), "2 rótulos selecionados")
        self.assertIn("bug", dialog.label_button.toolTip())

    def test_manual_existing_label_is_combined_with_selected_labels(self):
        dialog = _CreateIssueDialog(labels=[{"name": "bug", "color": "d73a4a"}])
        dialog.label_actions[0].setChecked(True)
        dialog.manual_labels.setText("help wanted")

        self.assertEqual(dialog.values()["labels"], "bug, help wanted")

    def test_invalid_color_uses_safe_fallback_swatch(self):
        dialog = _CreateIssueDialog(labels=[{"name": "bug", "color": "not-a-color"}])
        self.assertFalse(dialog.label_actions[0].icon().isNull())


if __name__ == "__main__":
    unittest.main()
