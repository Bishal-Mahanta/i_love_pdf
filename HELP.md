# PDF Tool Help

## First-time setup

Run this once from the project folder:

```bash
python3 -m pip install -r requirements.txt
```

## Folder conventions

- Put PDFs in `input/` for PDF operations.
- Put images in `images/` for image-to-PDF conversion.
- Results are written to `output/`.
- Files are processed in natural filename order: `2-file.pdf` comes before `10-file.pdf`.

Use numeric prefixes such as `1-`, `2-`, and `3-` to control the order.

## Merge all PDFs

```bash
python3 pdf_booklet.py merge
```

Creates `output/merge.pdf` from every PDF in `input/`.

Add blank pages after every input PDF so each ends on a four-page boundary:

```bash
python3 pdf_booklet.py merge --pad-each-document
```

## Create a print booklet

```bash
python3 pdf_booklet.py booklet
```

Creates `output/booklet.pdf`. Print it double-sided, flip on the long edge, at Actual Size, then fold the sheets.

To keep each input PDF as a separate booklet, preventing question papers from mixing:

```bash
python3 pdf_booklet.py booklet --keep-documents-separate
```

For US Letter paper:

```bash
python3 pdf_booklet.py booklet --paper letter
```

## Merge only selected pages

First show each PDF's source number and page count:

```bash
python3 pdf_booklet.py merge-selected --list-inputs
```

Then make one merged PDF using selections in the desired output order:

```bash
python3 pdf_booklet.py merge-selected \
  --select 1:1-3,5 \
  --select 2:odd \
  --select 3:even
```

Creates `output/merge-selected.pdf`.

Selection syntax:

- `1:all` - every page from source PDF 1
- `1:odd` - odd pages from source PDF 1
- `1:even` - even pages from source PDF 1
- `2:4` - page 4 from source PDF 2
- `2:1-3,5,8-10` - selected ranges and pages from source PDF 2

## Split selected pages into PDFs

Create one PDF for each selection:

```bash
python3 pdf_booklet.py split-selected \
  --select 1:1-3 \
  --select 2:odd
```

Files are created in `output/splits/`.

To save every selected page as its own PDF:

```bash
python3 pdf_booklet.py split-selected --select 1:all --one-per-page
```

## Separate PDF pages by language

```bash
python3 pdf_booklet.py split-languages
```

Creates language-specific PDFs in `output/languages/` for English, French, Hindi, Bengali, and Nepali pages.

Pages containing substantial text from multiple scripts go to `mixed-language-pages.pdf`. Pages without readable selectable text go to `unclassified-pages.pdf`. Scanned PDFs need OCR before language detection can work reliably.

## Convert PDFs

Convert every PDF in `input/` to editable Word documents:

```bash
python3 pdf_booklet.py convert-docx
```

Results: `output/docx/`

Convert PDF tables and text to Excel workbooks:

```bash
python3 pdf_booklet.py convert-excel
```

Results: `output/excel/`

Convert each PDF page to a PowerPoint slide:

```bash
python3 pdf_booklet.py convert-pptx
```

Results: `output/pptx/`

DOCX and Excel need selectable text in the PDF. Complex layouts may need cleanup. PPTX preserves visual appearance, but its slide content is an image rather than editable text.

## Convert images to one PDF

Put JPG, JPEG, PNG, WebP, BMP, or TIFF images in `images/`, then run:

```bash
python3 pdf_booklet.py images-to-pdf
```

Creates `output/images.pdf`, one fitted portrait A4 page per image.

Use another image folder or US Letter paper when needed:

```bash
python3 pdf_booklet.py images-to-pdf --image-dir my-photos --paper letter
```

## Use another PDF folder

For PDF commands, replace `input/` with another folder using `--input-dir`:

```bash
python3 pdf_booklet.py booklet --input-dir my-pdfs --keep-documents-separate
python3 pdf_booklet.py convert-docx --input-dir my-pdfs
```
