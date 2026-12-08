#!/usr/bin/env python3
"""Merge PDFs and impose them for duplex booklet printing.

Requires: pypdf (install with: python -m pip install pypdf)
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Iterable

try:
    from pypdf import PdfReader, PdfWriter, Transformation
except ImportError:  # Keep the error useful when launched from a file manager.
    print(
        "Missing dependency: pypdf. Install it with: python -m pip install pypdf",
        file=sys.stderr,
    )
    raise SystemExit(2)

try:
    from langdetect import DetectorFactory, LangDetectException, detect
except ImportError:
    print(
        "Missing dependency: langdetect. Install it with: python -m pip install -r requirements.txt",
        file=sys.stderr,
    )
    raise SystemExit(2)

DetectorFactory.seed = 0


# PDF points. A4 landscape is a common booklet sheet; use --paper letter if needed.
PAPER_SIZES = {
    "a4": (841.89, 595.28),
    "letter": (792.0, 612.0),
}

LANGUAGE_NAMES = {
    "english": "English",
    "french": "French",
    "hindi": "Hindi",
    "bengali": "Bengali",
    "nepali": "Nepali",
    "mixed-language-pages": "Mixed language",
    "unclassified-pages": "Unclassified",
}

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


def detect_page_language(text: str) -> str:
    """Classify the primary language of an extractable-text PDF page.

    A page with substantial text from more than one supported script is kept in
    its own output rather than copied into multiple language PDFs.
    """
    bengali = sum("\u0980" <= char <= "\u09ff" for char in text)
    devanagari = sum("\u0900" <= char <= "\u097f" for char in text)
    latin = sum(char.isascii() and char.isalpha() for char in text)
    script_counts = {"bengali": bengali, "devanagari": devanagari, "latin": latin}
    present = [(script, count) for script, count in script_counts.items() if count >= 5]
    if len(present) > 1:
        dominant, dominant_count = max(present, key=lambda item: item[1])
        second_count = sorted((count for _, count in present), reverse=True)[1]
        # A translated heading is common in school papers. Treat it as part of
        # the dominant-language page unless the scripts are genuinely balanced.
        if dominant_count < second_count * 3:
            return "mixed-language-pages"
    elif present:
        dominant = present[0][0]
    else:
        return "unclassified-pages"
    if dominant == "bengali":
        return "bengali"
    if dominant == "devanagari":
        try:
            return "nepali" if detect(text) == "ne" else "hindi"
        except LangDetectException:
            return "hindi"
    if dominant == "latin":
        try:
            detected = detect(text)
        except LangDetectException:
            return "unclassified-pages"
        if detected == "fr":
            return "french"
        if detected == "en":
            return "english"
    return "unclassified-pages"


def split_pdfs_by_language(
    files: Iterable[str | Path], output_dir: str | Path
) -> dict[str, int]:
    """Copy source pages into one PDF per detected language."""
    writers: dict[str, PdfWriter] = {}
    counts: dict[str, int] = {}
    for file in files:
        path = Path(file)
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            raise ValueError(f"Encrypted PDFs are not supported: {path.name}")
        for page in reader.pages:
            language = detect_page_language(page.extract_text() or "")
            writers.setdefault(language, PdfWriter()).add_page(page)
            counts[language] = counts.get(language, 0) + 1
    destination = Path(output_dir)
    for language, writer in writers.items():
        _write(writer, destination / f"{language}.pdf")
    return counts


def pdfs_in_folder(folder: str | Path) -> list[Path]:
    """Return top-level PDFs in predictable filename order."""
    path = Path(folder)
    if not path.is_dir():
        raise NotADirectoryError(f"Input folder does not exist: {path}")
    files = sorted(
        (
            item
            for item in path.iterdir()
            if item.is_file() and item.suffix.lower() == ".pdf"
        ),
        key=lambda item: tuple(
            (0, int(part)) if part.isdigit() else (1, part.casefold())
            for part in re.split(r"(\d+)", item.name)
        ),
    )
    if not files:
        raise ValueError(f"No PDF files found in: {path}")
    return files


def images_in_folder(folder: str | Path) -> list[Path]:
    """Return supported image files in natural filename order."""
    path = Path(folder)
    if not path.is_dir():
        raise NotADirectoryError(f"Image folder does not exist: {path}")
    files = sorted(
        (
            item
            for item in path.iterdir()
            if item.is_file() and item.suffix.lower() in IMAGE_EXTENSIONS
        ),
        key=lambda item: tuple(
            (0, int(part)) if part.isdigit() else (1, part.casefold())
            for part in re.split(r"(\d+)", item.name)
        ),
    )
    if not files:
        raise ValueError(f"No supported image files found in: {path}")
    return files


def images_to_pdf(
    files: Iterable[str | Path], output: str | Path, paper: str = "a4"
) -> int:
    """Fit images proportionally onto A4 or Letter pages and save one PDF."""
    from PIL import Image, ImageOps, ImageSequence

    if paper not in PAPER_SIZES:
        raise ValueError(f"Unsupported paper size: {paper}")
    points_width, points_height = sorted(PAPER_SIZES[paper])
    page_size = (round(points_width / 72 * 150), round(points_height / 72 * 150))
    pages = []
    for file in files:
        with Image.open(file) as source:
            for frame in ImageSequence.Iterator(source):
                image = ImageOps.exif_transpose(frame.copy())
                if image.mode in ("RGBA", "LA") or (
                    image.mode == "P" and "transparency" in image.info
                ):
                    image = image.convert("RGBA")
                    background = Image.new("RGB", image.size, "white")
                    background.paste(image, mask=image.getchannel("A"))
                    image = background
                else:
                    image = image.convert("RGB")
                image.thumbnail(page_size, Image.Resampling.LANCZOS)
                page = Image.new("RGB", page_size, "white")
                page.paste(
                    image,
                    (
                        (page_size[0] - image.width) // 2,
                        (page_size[1] - image.height) // 2,
                    ),
                )
                pages.append(page)
    if not pages:
        raise ValueError("No image pages were found.")
    destination = Path(output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    pages[0].save(
        destination, "PDF", save_all=True, append_images=pages[1:], resolution=150.0
    )
    return len(pages)


def load_documents(files: Iterable[str | Path]):
    """Read every input as its own page group."""
    documents = []
    for file in files:
        path = Path(file)
        if not path.is_file():
            raise FileNotFoundError(f"Not a file: {path}")
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            raise ValueError(f"Encrypted PDFs are not supported: {path.name}")
        if len(reader.pages) == 0:
            raise ValueError(f"No pages were found in: {path.name}")
        documents.append(list(reader.pages))
    if not documents:
        raise ValueError("No pages were found in the selected PDFs.")
    return documents


def load_pages(files: Iterable[str | Path]):
    """Read all source pages as one continuous document."""
    return [page for document in load_documents(files) for page in document]


def merge_pdfs(
    files: Iterable[str | Path], output: str | Path, pad_each_document: bool = False
) -> int:
    """Concatenate PDFs; optionally pad every source PDF to four pages."""
    documents = load_documents(files)
    writer = PdfWriter()
    count = 0
    for document in documents:
        for page in document:
            writer.add_page(page)
        count += len(document)
        if pad_each_document:
            blanks = (-len(document)) % 4
            for _ in range(blanks):
                writer.add_blank_page(width=595.28, height=841.89)
            count += blanks
    _write(writer, output)
    return count


def selected_page_numbers(specification: str, page_count: int) -> list[int]:
    """Parse ``all``, ``odd``, ``even``, or 1-based page ranges."""
    specification = specification.strip().lower()
    if specification == "all":
        return list(range(1, page_count + 1))
    if specification == "odd":
        return list(range(1, page_count + 1, 2))
    if specification == "even":
        return list(range(2, page_count + 1, 2))
    numbers = []
    for part in specification.split(","):
        match = re.fullmatch(r"(\d+)(?:-(\d+))?", part.strip())
        if not match:
            raise ValueError(
                f"Invalid page selection {specification!r}. Use all, odd, even, or ranges such as 1-3,5."
            )
        start, end = int(match.group(1)), int(match.group(2) or match.group(1))
        if start < 1 or end < start or end > page_count:
            raise ValueError(
                f"Page selection {part!r} is outside pages 1-{page_count}."
            )
        numbers.extend(range(start, end + 1))
    return numbers


def merge_selected_pages(
    files: Iterable[str | Path], selections: Iterable[str], output: str | Path
) -> int:
    """Merge selected pages using ``source-number:page-specification`` entries."""
    documents = load_documents(files)
    writer = PdfWriter()
    count = 0
    for selection in selections:
        source, separator, page_specification = selection.partition(":")
        if not separator or not source.isdigit():
            raise ValueError(
                f"Invalid selection {selection!r}. Use a source number and colon, for example 2:1-3."
            )
        source_number = int(source)
        if not 1 <= source_number <= len(documents):
            raise ValueError(
                f"Source {source_number} does not exist. Choose a source from 1-{len(documents)}."
            )
        document = documents[source_number - 1]
        for page_number in selected_page_numbers(page_specification, len(document)):
            writer.add_page(document[page_number - 1])
            count += 1
    if not count:
        raise ValueError("No pages were selected.")
    _write(writer, output)
    return count


def split_selected_pages(
    files: Iterable[str | Path],
    selections: Iterable[str],
    output_dir: str | Path,
    one_per_page: bool = False,
) -> list[Path]:
    """Write each selection to its own PDF, or split selected pages individually."""
    paths = [Path(file) for file in files]
    documents = load_documents(paths)
    destination = Path(output_dir)
    created = []
    for selection_number, selection in enumerate(selections, 1):
        source, separator, page_specification = selection.partition(":")
        if not separator or not source.isdigit():
            raise ValueError(
                f"Invalid selection {selection!r}. Use a source number and colon, for example 2:1-3."
            )
        source_number = int(source)
        if not 1 <= source_number <= len(documents):
            raise ValueError(
                f"Source {source_number} does not exist. Choose a source from 1-{len(documents)}."
            )
        document = documents[source_number - 1]
        page_numbers = selected_page_numbers(page_specification, len(document))
        groups = (
            ([page_number] for page_number in page_numbers)
            if one_per_page
            else [page_numbers]
        )
        stem = re.sub(r"[^A-Za-z0-9._-]+", "-", paths[source_number - 1].stem).strip(
            "-"
        )
        for group_number, group in enumerate(groups, 1):
            writer = PdfWriter()
            for page_number in group:
                writer.add_page(document[page_number - 1])
            label = "-".join(str(page_number) for page_number in group)
            filename = (
                f"{selection_number:02d}-{group_number:02d}-{stem}-pages-{label}.pdf"
            )
            output = destination / filename
            _write(writer, output)
            created.append(output)
    if not created:
        raise ValueError("No pages were selected.")
    return created


def convert_to_docx(files: Iterable[str | Path], output_dir: str | Path) -> list[Path]:
    """Convert extractable PDF text to editable DOCX files, one per source PDF."""
    from docx import Document
    from docx.oxml.ns import qn

    def add_multilingual_text(document, text: str) -> None:
        paragraph = document.add_paragraph()
        current_font, characters = "Noto Sans", []
        for character in text:
            font = (
                "Noto Sans Devanagari"
                if "\u0900" <= character <= "\u097f"
                else (
                    "Noto Sans Bengali"
                    if "\u0980" <= character <= "\u09ff"
                    else "Noto Sans"
                )
            )
            if characters and font != current_font:
                run = paragraph.add_run("".join(characters))
                run.font.name = current_font
                run._element.rPr.rFonts.set(qn("w:eastAsia"), current_font)
                characters = []
            current_font = font
            characters.append(character)
        if characters:
            run = paragraph.add_run("".join(characters))
            run.font.name = current_font
            run._element.rPr.rFonts.set(qn("w:eastAsia"), current_font)

    created = []
    for file in files:
        path = Path(file)
        reader = PdfReader(str(path))
        document = Document()
        document.add_heading(path.stem, level=0)
        for number, page in enumerate(reader.pages, 1):
            document.add_heading(f"Page {number}", level=1)
            add_multilingual_text(
                document, page.extract_text() or "[No selectable text on this page]"
            )
            if number < len(reader.pages):
                document.add_page_break()
        output = Path(output_dir) / f"{path.stem}.docx"
        output.parent.mkdir(parents=True, exist_ok=True)
        document.save(output)
        created.append(output)
    return created


def convert_to_excel(files: Iterable[str | Path], output_dir: str | Path) -> list[Path]:
    """Convert detected PDF tables to Excel; retain non-table page text in a sheet."""
    import pdfplumber
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    created = []
    for file in files:
        path = Path(file)
        workbook = Workbook()
        workbook.remove(workbook.active)
        with pdfplumber.open(path) as pdf:
            for page_number, page in enumerate(pdf.pages, 1):
                tables = page.extract_tables()
                if tables:
                    for table_number, table in enumerate(tables, 1):
                        worksheet = workbook.create_sheet(
                            f"Page {page_number} table {table_number}"[:31]
                        )
                        for row in table:
                            worksheet.append([cell or "" for cell in row])
                        for cell in worksheet[1]:
                            cell.font = Font(bold=True)
                        for column in worksheet.columns:
                            letter = column[0].column_letter
                            worksheet.column_dimensions[letter].width = min(
                                50,
                                max(
                                    12,
                                    max(len(str(cell.value or "")) for cell in column)
                                    + 2,
                                ),
                            )
                else:
                    worksheet = workbook.create_sheet(f"Page {page_number}"[:31])
                    worksheet.append(
                        [page.extract_text() or "[No selectable text on this page]"]
                    )
                    worksheet.column_dimensions["A"].width = 100
                    worksheet["A1"].alignment = Alignment(
                        wrap_text=True, vertical="top"
                    )
        output = Path(output_dir) / f"{path.stem}.xlsx"
        output.parent.mkdir(parents=True, exist_ok=True)
        workbook.save(output)
        created.append(output)
    return created


def convert_to_pptx(files: Iterable[str | Path], output_dir: str | Path) -> list[Path]:
    """Create a visual PowerPoint conversion with one rendered PDF page per slide."""
    from PIL import Image
    from pptx import Presentation
    from pptx.util import Inches

    created = []
    for file in files:
        path = Path(file)
        presentation = Presentation()
        presentation.slide_width, presentation.slide_height = Inches(13.333), Inches(
            7.5
        )
        blank = presentation.slide_layouts[6]
        with tempfile.TemporaryDirectory() as temporary:
            prefix = Path(temporary) / "page"
            subprocess.run(
                ["pdftoppm", "-png", "-r", "150", str(path), str(prefix)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            images = sorted(
                Path(temporary).glob("page-*.png"),
                key=lambda image: int(image.stem.rsplit("-", 1)[1]),
            )
            if not images:
                raise ValueError(f"Could not render pages from: {path.name}")
            for image in images:
                slide = presentation.slides.add_slide(blank)
                with Image.open(image) as rendered:
                    image_ratio = rendered.width / rendered.height
                slide_ratio = presentation.slide_width / presentation.slide_height
                if image_ratio >= slide_ratio:
                    width = presentation.slide_width
                    height = int(width / image_ratio)
                    left, top = 0, (presentation.slide_height - height) // 2
                else:
                    height = presentation.slide_height
                    width = int(height * image_ratio)
                    left, top = (presentation.slide_width - width) // 2, 0
                slide.shapes.add_picture(
                    str(image), left, top, width=width, height=height
                )
        output = Path(output_dir) / f"{path.stem}.pptx"
        output.parent.mkdir(parents=True, exist_ok=True)
        presentation.save(output)
        created.append(output)
    return created


def input_listing(files: Iterable[str | Path]) -> list[str]:
    """Format source numbers, names, and page counts for selection help."""
    paths = list(files)
    documents = load_documents(paths)
    return [
        f"{number}: {path.name} ({len(document)} pages)"
        for number, (path, document) in enumerate(zip(paths, documents), 1)
    ]


def _write(writer: PdfWriter, output: str | Path) -> None:
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as stream:
        writer.write(stream)


def _place(
    page, destination, x: float, y: float, width: float, height: float, margin: float
) -> None:
    """Scale a source page proportionally into one half-sheet slot."""
    source_width = float(page.mediabox.width)
    source_height = float(page.mediabox.height)
    if source_width <= 0 or source_height <= 0:
        raise ValueError("A source page has an invalid page size.")
    available_width, available_height = width - 2 * margin, height - 2 * margin
    scale = min(available_width / source_width, available_height / source_height)
    draw_width, draw_height = source_width * scale, source_height * scale
    offset_x = x + (width - draw_width) / 2
    offset_y = y + (height - draw_height) / 2
    destination.merge_transformed_page(
        page, Transformation().scale(scale).translate(offset_x, offset_y)
    )


def make_booklet(
    files: Iterable[str | Path],
    output: str | Path,
    paper: str = "a4",
    margin: float = 18,
    keep_documents_separate: bool = False,
) -> tuple[int, int]:
    """Create duplex booklet imposition: print double-sided and fold the stack.

    Pages are padded with blanks to a multiple of four. With
    ``keep_documents_separate=True``, every input PDF is its own booklet.
    """
    if paper not in PAPER_SIZES:
        raise ValueError(f"Unsupported paper size: {paper}")
    if margin < 0:
        raise ValueError("Margin must be zero or positive.")
    documents = load_documents(files)
    original_count = sum(len(document) for document in documents)
    if not keep_documents_separate:
        documents = [[page for document in documents for page in document]]
    sheet_width, sheet_height = PAPER_SIZES[paper]
    half_width = sheet_width / 2
    writer = PdfWriter()

    padded_count = 0
    for document in documents:
        document += [None] * ((-len(document)) % 4)
        padded_count += len(document)
        # For each folded sheet, outer pages print on the front and inner pages
        # print on the back. Long-edge duplex flip is the normal printer setting.
        for sheet in range(len(document) // 4):
            low, high = sheet * 2, len(document) - 1 - sheet * 2
            front = writer.add_blank_page(width=sheet_width, height=sheet_height)
            back = writer.add_blank_page(width=sheet_width, height=sheet_height)
            for page, target, x in (
                (document[high], front, 0),
                (document[low], front, half_width),
                (document[low + 1], back, 0),
                (document[high - 1], back, half_width),
            ):
                if page is not None:
                    _place(page, target, x, 0, half_width, sheet_height, margin)
    _write(writer, output)
    return original_count, padded_count


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Merge PDFs or create a duplex-print booklet."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("merge", "combine PDFs in the given order"),
        ("booklet", "combine PDFs and impose a folded booklet"),
        ("split-languages", "separate pages into PDFs by detected language"),
        ("merge-selected", "merge only specified pages from input PDFs"),
        ("split-selected", "split specified pages from input PDFs"),
        ("convert-docx", "convert PDFs to editable Word documents"),
        ("convert-excel", "convert PDF tables and text to Excel workbooks"),
        ("convert-pptx", "convert PDF pages to PowerPoint slides"),
    ):
        command = subparsers.add_parser(name, help=help_text)
        command.add_argument(
            "inputs",
            nargs="*",
            help="optional input PDFs, in reading order (otherwise uses input/)",
        )
        command.add_argument(
            "--input-dir",
            help="folder containing PDFs; files are processed alphabetically",
        )
        if name in (
            "split-languages",
            "split-selected",
            "convert-docx",
            "convert-excel",
            "convert-pptx",
        ):
            command.add_argument(
                "--output-dir",
                help=(
                    "folder for language PDFs (default: output/languages)"
                    if name == "split-languages"
                    else (
                        "folder for split PDFs (default: output/splits)"
                        if name == "split-selected"
                        else f"folder for converted files (default: output/{name.removeprefix('convert-')})"
                    )
                ),
            )
        else:
            command.add_argument(
                "-o", "--output", help="output PDF path (default: output/<command>.pdf)"
            )
        if name in ("merge-selected", "split-selected"):
            command.add_argument(
                "--select",
                action="append",
                help="source and pages, e.g. --select 1:odd or --select 2:1-3,5; repeat in output order",
            )
            command.add_argument(
                "--list-inputs",
                action="store_true",
                help="show the numbered PDFs and their page counts, then exit",
            )
        if name == "split-selected":
            command.add_argument(
                "--one-per-page",
                action="store_true",
                help="save every selected page as a separate PDF",
            )
        if name == "merge":
            command.add_argument(
                "--pad-each-document",
                action="store_true",
                help="add blank pages after every input PDF so each has a multiple of four pages",
            )
        if name == "booklet":
            command.add_argument("--paper", choices=PAPER_SIZES, default="a4")
            command.add_argument(
                "--margin",
                type=float,
                default=18,
                help="page margin in points (default: 18)",
            )
            command.add_argument(
                "--keep-documents-separate",
                action="store_true",
                help="make each input PDF its own booklet; prevents pages from different PDFs sharing sheets",
            )
    image_command = subparsers.add_parser(
        "images-to-pdf", help="combine image files into one PDF"
    )
    image_command.add_argument(
        "--image-dir",
        default="images",
        help="folder containing images (default: images/)",
    )
    image_command.add_argument(
        "-o", "--output", default="output/images.pdf", help="output PDF path"
    )
    image_command.add_argument("--paper", choices=PAPER_SIZES, default="a4")
    args = parser.parse_args()
    if args.command == "images-to-pdf":
        count = images_to_pdf(images_in_folder(args.image_dir), args.output, args.paper)
        print(f"Created {count}-page PDF: {args.output}")
        return
    if args.inputs and args.input_dir:
        parser.error("use either input PDFs or --input-dir, not both")
    files = args.inputs or pdfs_in_folder(args.input_dir or "input")
    if args.command == "split-languages":
        output_dir = args.output_dir or Path("output") / "languages"
        counts = split_pdfs_by_language(files, output_dir)
        for language, count in sorted(counts.items()):
            print(
                f"{LANGUAGE_NAMES[language]}: {count} page(s) -> {output_dir / (language + '.pdf')}"
            )
    elif args.command in ("convert-docx", "convert-excel", "convert-pptx"):
        folder_name = args.command.removeprefix("convert-")
        output_dir = args.output_dir or Path("output") / folder_name
        converter = {
            "convert-docx": convert_to_docx,
            "convert-excel": convert_to_excel,
            "convert-pptx": convert_to_pptx,
        }[args.command]
        created = converter(files, output_dir)
        print(f"Created {len(created)} converted file(s) in {output_dir}")
    elif args.command == "split-selected":
        if args.list_inputs:
            print("Input PDFs:")
            print("\n".join(input_listing(files)))
            return
        if not args.select:
            parser.error(
                "split-selected requires at least one --select entry; use --list-inputs to see source numbers"
            )
        output_dir = args.output_dir or Path("output") / "splits"
        created = split_selected_pages(
            files, args.select, output_dir, args.one_per_page
        )
        print(f"Created {len(created)} PDF file(s) in {output_dir}")
    elif args.command == "merge-selected":
        if args.list_inputs:
            print("Input PDFs:")
            print("\n".join(input_listing(files)))
            return
        if not args.select:
            parser.error(
                "merge-selected requires at least one --select entry; use --list-inputs to see source numbers"
            )
        output = args.output or Path("output") / "merge-selected.pdf"
        count = merge_selected_pages(files, args.select, output)
        print(f"Merged {count} selected pages into {output}")
    elif args.command == "merge":
        output = args.output or Path("output") / f"{args.command}.pdf"
        count = merge_pdfs(files, output, args.pad_each_document)
        print(f"Merged {count} pages into {output}")
    else:
        output = args.output or Path("output") / f"{args.command}.pdf"
        source, padded = make_booklet(
            files,
            output,
            args.paper,
            args.margin,
            args.keep_documents_separate,
        )
        note = f" ({padded - source} blank page(s) added)" if padded != source else ""
        print(
            f"Created {padded // 2} booklet sheet sides from {source} source pages{note}: {output}"
        )
        print("Print double-sided, flip on the long edge, then fold the sheets.")


if __name__ == "__main__":
    main()
