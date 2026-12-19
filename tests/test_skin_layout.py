import ast
import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace


SOURCE = Path(__file__).resolve().parents[1] / "src" / "plugin.py"
TREE = ast.parse(SOURCE.read_text(encoding="utf-8"))


def assigned_value(body, name):
	for statement in body:
		if isinstance(statement, ast.Assign) and any(
			isinstance(target, ast.Name) and target.id == name for target in statement.targets
		):
			return statement.value
	raise AssertionError("Missing assignment: " + name)


def class_body(name):
	return next(node.body for node in TREE.body if isinstance(node, ast.ClassDef) and node.name == name)


def pair(value):
	return tuple(int(part) for part in value.split(","))


class SkinLayoutTests(unittest.TestCase):
	def setUp(self):
		self.skin = ET.fromstring(ast.literal_eval(assigned_value(TREE.body, "SIGNAL_FINDER_SKIN")))

	def test_all_finder_variants_share_the_layout(self):
		for name in ("SignalFinder", "SignalFinderMultistream", "SignalFinderMultistreamT2MI"):
			with self.subTest(name=name):
				skin = assigned_value(class_body(name), "skin")
				self.assertIsInstance(skin, ast.Name)
				self.assertEqual(skin.id, "SIGNAL_FINDER_SKIN")

	def test_widgets_fit_without_overlapping(self):
		width, height = pair(self.skin.attrib["size"])
		self.assertEqual(pair(self.skin.attrib["resolution"]), (1280, 720))
		self.assertLess(width, 1280)
		self.assertLess(height, 720)
		rectangles = []
		for widget in self.skin:
			x, y = pair(widget.attrib["position"])
			w, h = pair(widget.attrib["size"])
			with self.subTest(widget=widget.attrib):
				self.assertGreater(w, 0)
				self.assertGreater(h, 0)
				self.assertGreaterEqual(x, 0)
				self.assertGreaterEqual(y, 0)
				self.assertLessEqual(x + w, width)
				self.assertLessEqual(y + h, height)
				# Background panels and accent shapes deliberately sit behind content.
				if widget.tag == "eLabel" and "text" not in widget.attrib:
					continue
				for left, top, right, bottom in rectangles:
					self.assertFalse(x < right and x + w > left and y < bottom and y + h > top)
			rectangles.append((x, y, x + w, y + h))

	def test_config_rows_and_frontend_sources(self):
		named = {widget.attrib["name"]: widget for widget in self.skin if "name" in widget.attrib}
		self.assertEqual(set(named), {"pos", "status", "config", "Cancel", "introduction", "Scan", "settingsHeading"})
		config = named["config"]
		row_height = int(config.attrib["itemHeight"])
		font_size = int(config.attrib["font"].split(";")[1])
		self.assertGreater(row_height, font_size)
		self.assertEqual(pair(config.attrib["size"])[1] % row_height, 0)
		self.assertEqual(config.attrib["transparent"], "0")
		self.assertIn("backgroundColorSelected", config.attrib)
		self.assertEqual(
			{element.text for element in self.skin.findall("./widget/convert") if element.attrib.get("type") == "FrontendInfo"},
			{"SNR", "AGC", "BER", "SNRdB", "LOCK"},
		)

	def test_transponder_list_has_a_design_resolution(self):
		skin = ET.fromstring(ast.literal_eval(assigned_value(class_body("TranspondersList"), "skin")))
		self.assertEqual(pair(skin.attrib["resolution"]), (1280, 720))

	def test_window_has_safe_margins_and_custom_title(self):
		width, height = pair(self.skin.attrib["size"])
		self.assertGreaterEqual((1280 - width) // 2, 64)
		self.assertGreaterEqual((720 - height) // 2, 48)
		self.assertEqual(self.skin.attrib["flags"], "wfNoBorder")
		self.assertIsNotNone(self.skin.find("./widget[@source='Title']"))

	def test_corner_radii_scale_with_desktop_height(self):
		function = next(node for node in TREE.body if isinstance(node, ast.FunctionDef) and node.name == "scaleSkinCorners")
		for height in (720, 1080, 1440, 2160):
			with self.subTest(height=height):
				desktop = SimpleNamespace(size=lambda: SimpleNamespace(height=lambda: height))
				namespace = {"re": re, "getDesktop": lambda _: desktop}
				exec(compile(ast.Module(body=[function], type_ignores=[]), str(SOURCE), "exec"), namespace)
				skin = ast.literal_eval(assigned_value(TREE.body, "SIGNAL_FINDER_SKIN"))
				scaled = ET.fromstring(namespace["scaleSkinCorners"](skin))
				self.assertEqual(scaled.attrib["cornerRadius"], str(int(16 * height / 720)))
				self.assertEqual(scaled.find("./eLabel").attrib["cornerRadius"], "%d;top" % round(15 * height / 720))


if __name__ == "__main__":
	unittest.main()
