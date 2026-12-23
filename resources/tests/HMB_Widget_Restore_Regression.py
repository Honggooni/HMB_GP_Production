"""Shared widget rules independent of a particular Griptape build."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _hmb_common import ensure_parameter_widget


class Widget:
    def __init__(self, name, library, synced_parameters=None):
        self.name, self.library = name, library
        self.synced_parameters = synced_parameters or []


class Field:
    def __init__(self, *traits):
        self.traits = list(traits)
        self.ui_options = {"width": 900}
        self.events = []

    def find_elements_by_type(self, kind, *, find_recursively):
        assert not find_recursively
        return [trait for trait in self.traits if isinstance(trait, kind)]

    def add_trait(self, trait):
        self.events.append("add")
        self.traits.append(trait)

    def remove_trait(self, trait):
        self.events.append("remove")
        self.traits.remove(trait)

    def remove_ui_options_key(self, key):
        self.ui_options.pop(key)


def restore(field, sync=None, kind=Widget):
    return ensure_parameter_widget(field, kind, name="Panel", library="HMB_GP_Production", synced_parameters=sync)


class RestoredWidget(unittest.TestCase):
    def test_each_row_has_its_own_trait_and_sync_list(self):
        rows = [Field() for _ in range(5)]
        sync = ["prompt", "additional_context", "output"]
        for row in rows:
            self.assertTrue(restore(row, sync))
            self.assertFalse(restore(row, sync))
            self.assertEqual(row.events, ["add"])
        rows[0].traits[0].synced_parameters.append("tools")
        self.assertTrue(restore(rows[0], sync))
        for row in rows[1:]:
            self.assertFalse(restore(row, sync))
            self.assertEqual(row.events, ["add"])
        self.assertEqual(len(sync), 3)

    def test_keep_correct_instance_and_unrelated_traits(self):
        original, other = Widget("Panel", "HMB_GP_Production"), object()
        field = Field(other, Widget("Panel", "foreign"), original, Widget("Panel", "HMB_GP_Production"))
        field.ui_options["synced_parameters"] = ["tools"]
        self.assertTrue(restore(field))
        self.assertFalse(restore(field))
        self.assertEqual(field.traits, [other, original])
        self.assertEqual(field.ui_options, {"width": 900})
        self.assertEqual(field.events, ["remove", "remove"])

    def test_failed_attach_restores_previous_trait(self):
        class RejectReplacement(Field):
            def add_trait(self, widget):
                if widget.name == "Panel":
                    raise ValueError("incompatible adapter")
                super().add_trait(widget)

        old = Widget("Previous", "HMB_GP_Production")
        field = RejectReplacement(old)
        with self.assertRaisesRegex(ValueError, "incompatible adapter"):
            restore(field)
        self.assertEqual(field.traits, [old])

    def test_optional_old_sync_api_does_not_mask_constructor_errors(self):
        class Legacy:
            def __init__(self, name, library):
                self.name, self.library = name, library

        class Broken(Widget):
            def __init__(self, **kwargs):
                raise TypeError("broken trait")

        field = Field()
        self.assertFalse(restore(field, kind=None))
        self.assertTrue(restore(field, ["prompt"], Legacy))
        self.assertFalse(restore(field, ["prompt"], Legacy))
        with self.assertRaisesRegex(TypeError, "broken trait"):
            restore(field, ["prompt"], Broken)


if __name__ == "__main__":
    unittest.main()
