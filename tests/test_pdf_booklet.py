import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
sys.path.insert(0, "/tmp/pdf-booklet-deps")

from pypdf import PdfReader
from reportlab.pdfgen import canvas
from pdf_booklet import (
    detect_page_language,
    make_booklet,
    merge_pdfs,
    merge_selected_pages,
    pdfs_in_folder,
    selected_page_numbers,
    split_selected_pages,
    split_pdfs_by_language,
)


class PdfBookletTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.source = self.folder / "source.pdf"
        pdf = canvas.Canvas(str(self.source), pagesize=(300, 400))
        for number in range(1, 6):
            pdf.setFont("Helvetica-Bold", 36)
            pdf.drawCentredString(150, 200, f"PAGE {number}")
            pdf.showPage()
        pdf.save()

    def tearDown(self):
        self.temp.cleanup()

    def test_merge_keeps_pages(self):
        output = self.folder / "merged.pdf"
        self.assertEqual(5, merge_pdfs([self.source], output))
        self.assertEqual(5, len(PdfReader(str(output)).pages))

    def test_booklet_orders_pages_and_pads_to_four(self):
        output = self.folder / "booklet.pdf"
        source_count, padded_count = make_booklet([self.source], output)
        self.assertEqual((5, 8), (source_count, padded_count))
        reader = PdfReader(str(output))
        self.assertEqual(4, len(reader.pages))
        # Sheet sides read left then right: blank/1, 2/blank, blank/3, 4/5.
        self.assertEqual("PAGE 1", reader.pages[0].extract_text().strip())
        self.assertEqual("PAGE 2", reader.pages[1].extract_text().strip())
        self.assertEqual("PAGE 3", reader.pages[2].extract_text().strip())
        self.assertEqual("PAGE 4 PAGE 5", reader.pages[3].extract_text().strip())

    def test_separate_booklets_do_not_mix_input_documents(self):
        first = self.folder / "first.pdf"
        pdf = canvas.Canvas(str(first), pagesize=(300, 400))
        for number in range(1, 4):
            pdf.drawCentredString(150, 200, f"FIRST {number}")
            pdf.showPage()
        pdf.save()
        second = self.folder / "second.pdf"
        pdf = canvas.Canvas(str(second), pagesize=(300, 400))
        for number in range(1, 3):
            pdf.drawCentredString(150, 200, f"SECOND {number}")
            pdf.showPage()
        pdf.save()
        output = self.folder / "separate.pdf"
        self.assertEqual((5, 8), make_booklet([first, second], output, keep_documents_separate=True))
        reader = PdfReader(str(output))
        self.assertEqual(4, len(reader.pages))
        first_text = " ".join(page.extract_text() or "" for page in reader.pages[:2])
        second_text = " ".join(page.extract_text() or "" for page in reader.pages[2:])
        self.assertNotIn("SECOND", first_text)
        self.assertNotIn("FIRST", second_text)

    def test_merge_can_pad_each_input_document(self):
        second = self.folder / "second.pdf"
        pdf = canvas.Canvas(str(second), pagesize=(300, 400))
        pdf.drawString(50, 200, "SECOND")
        pdf.save()
        output = self.folder / "padded-merge.pdf"
        self.assertEqual(12, merge_pdfs([self.source, second], output, pad_each_document=True))
        self.assertEqual(12, len(PdfReader(str(output)).pages))

    def test_merge_selected_pages_supports_ranges_odd_and_even(self):
        second = self.folder / "second.pdf"
        pdf = canvas.Canvas(str(second), pagesize=(300, 400))
        for number in range(1, 5):
            pdf.drawCentredString(150, 200, f"SECOND {number}")
            pdf.showPage()
        pdf.save()
        output = self.folder / "selected.pdf"
        self.assertEqual(
            7,
            merge_selected_pages([self.source, second], ["1:1-2,5", "2:even", "1:3-4"], output),
        )
        text = [page.extract_text().strip() for page in PdfReader(str(output)).pages]
        self.assertEqual(
            ["PAGE 1", "PAGE 2", "PAGE 5", "SECOND 2", "SECOND 4", "PAGE 3", "PAGE 4"],
            text,
        )
        self.assertEqual([1, 3, 5], selected_page_numbers("odd", 5))

    def test_split_selected_pages_supports_odd_pages_and_one_per_page(self):
        output = self.folder / "splits"
        grouped = split_selected_pages([self.source], ["1:odd"], output)
        self.assertEqual(1, len(grouped))
        self.assertEqual(3, len(PdfReader(str(grouped[0])).pages))
        separate = split_selected_pages([self.source], ["1:2-3"], output, one_per_page=True)
        self.assertEqual(2, len(separate))
        self.assertEqual(["PAGE 2", "PAGE 3"], [PdfReader(str(path)).pages[0].extract_text().strip() for path in separate])

    def test_folder_input_uses_only_pdfs_in_natural_filename_order(self):
        folder = self.folder / "input"
        folder.mkdir()
        for name in ("10-last.pdf", "2-second.pdf", "1-first.PDF"):
            (folder / name).write_bytes(self.source.read_bytes())
        (folder / "notes.txt").write_text("not a PDF")
        self.assertEqual(
            ["1-first.PDF", "2-second.pdf", "10-last.pdf"],
            [item.name for item in pdfs_in_folder(folder)],
        )

    def test_detects_supported_languages_and_mixed_script_pages(self):
        self.assertEqual("english", detect_page_language("This is an English practice paper about algebra."))
        self.assertEqual("french", detect_page_language("Bonjour, ceci est une feuille de questions en français."))
        self.assertEqual("hindi", detect_page_language("यह गणित के प्रश्नों की एक हिंदी अभ्यास पत्रिका है।"))
        self.assertEqual("bengali", detect_page_language("এটি গণিতের প্রশ্নের একটি বাংলা অনুশীলন পত্র।"))
        self.assertEqual("nepali", detect_page_language("यो गणितका प्रश्नहरूको नेपाली अभ्यास पत्र हो।"))
        self.assertEqual("mixed-language-pages", detect_page_language("English instructions. यह हिंदी निर्देश हैं।"))
        self.assertEqual(
            "hindi",
            detect_page_language("MATHEMATICS PRACTICE PAPER " + "यह हिंदी गणित प्रश्नों की अभ्यास पत्रिका है। " * 4),
        )

    def test_split_creates_a_language_pdf(self):
        english = self.folder / "english.pdf"
        pdf = canvas.Canvas(str(english), pagesize=(300, 400))
        for _ in range(2):
            pdf.drawString(40, 200, "This English mathematics practice paper contains questions and answers.")
            pdf.showPage()
        pdf.save()
        output = self.folder / "languages"
        self.assertEqual({"english": 2}, split_pdfs_by_language([english], output))
        self.assertEqual(2, len(PdfReader(str(output / "english.pdf")).pages))


if __name__ == "__main__":
    unittest.main()
