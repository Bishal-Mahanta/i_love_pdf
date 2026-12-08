# PDF merge and booklet tool

This Python command-line tool combines several PDFs in order and can turn them into a folded, duplex-print booklet.

## Install

```bash
python3 -m pip install -r requirements.txt
```

## Folder-based use (recommended)

Put all source PDFs into an `input/` folder. Name them in the desired order, such as `1-cover.pdf`, `2-paper-a.pdf`, and `10-paper-b.pdf`. Then run:

```bash
python3 pdf_booklet.py merge
python3 pdf_booklet.py booklet --keep-documents-separate
```

The program reads every top-level `.pdf` in `input/`, in natural numeric order (so `2-paper.pdf` comes before `10-paper.pdf`), and creates `output/merge.pdf` or `output/booklet.pdf`. The `output/` folder is created automatically.

For a differently named input folder, use `--input-dir`:

```bash
python3 pdf_booklet.py booklet --input-dir my-question-papers --keep-documents-separate
```

## Separate pages by language

To group every page from the input folder into separate English, French, Hindi, Bengali, and Nepali PDFs:

```bash
python3 pdf_booklet.py split-languages
```

Outputs are written to `output/languages/`. A source PDF can contain different languages on different pages; each page is routed independently. Pages that contain substantial text in more than one script are kept in `mixed-language-pages.pdf`, and pages with too little extractable text are kept in `unclassified-pages.pdf` for review. This feature needs selectable text in the source PDFs; scanned/image-only pages need OCR before they can be identified.

## Merge selected pages

Use numbered PDFs from `input/` and first list their positions and page counts:

```bash
python3 pdf_booklet.py merge-selected --list-inputs
```

Then use one `--select` for each part of the desired output, in output order:

```bash
python3 pdf_booklet.py merge-selected \
  --select 1:1-3,5 \
  --select 2:odd \
  --select 3:even
```

This creates `output/merge-selected.pdf`. The number before `:` is the input PDF number from `--list-inputs`; pages are one-based. Valid page selections are `all`, `odd`, `even`, individual pages such as `4`, or comma-separated ranges such as `1-3,5,8-10`. You can repeat a source and arrange selections in any order.

## Split selected pages

Use the same selection format to create separate PDFs instead of one merged file:

```bash
python3 pdf_booklet.py split-selected \
  --select 1:1-3 \
  --select 2:odd
```

This writes one PDF for each selection to `output/splits/`. To save every selected page as its own PDF, add `--one-per-page`:

```bash
python3 pdf_booklet.py split-selected --select 1:all --one-per-page
```

`split-selected --list-inputs` shows the available source numbers and page counts.

## Convert PDFs

Convert every PDF in `input/` into a separate editable Word document:

```bash
python3 pdf_booklet.py convert-docx
```

Convert detected PDF tables and page text into Excel workbooks:

```bash
python3 pdf_booklet.py convert-excel
```

Convert each PDF page into a visually faithful PowerPoint slide:

```bash
python3 pdf_booklet.py convert-pptx
```

The results go to `output/docx/`, `output/excel/`, and `output/pptx/`. Word and Excel conversions depend on selectable PDF text and tables; complex visual formatting may need cleanup. PowerPoint preserves the page appearance, but slide content is an image rather than editable text.

## Convert images to one PDF

Put JPG, PNG, WebP, BMP, or TIFF images into `images/`, naming them in the desired order, then run:

```bash
python3 pdf_booklet.py images-to-pdf
```

This creates `output/images.pdf`, with one fitted A4 page per image. Use another image folder or Letter paper when needed:

```bash
python3 pdf_booklet.py images-to-pdf --image-dir my-photos --paper letter
```

## Individual-file use

```bash
python3 pdf_booklet.py merge chapter-1.pdf chapter-2.pdf -o output/combined.pdf
```

## Make a booklet

```bash
python3 pdf_booklet.py booklet cover.pdf chapter.pdf -o output/booklet.pdf
```

### Keep question papers separate

If each input PDF is a different question paper, use this mode:

```bash
python3 pdf_booklet.py booklet paper-a.pdf paper-b.pdf \
  --keep-documents-separate -o output/question-papers.pdf
```

Each input is independently padded to 4, 8, 12, and so on pages, then imposed as a separate booklet. For example, a 3-page paper and a 2-page paper each become a 4-page booklet. They will never be placed on the same sheet side. Keep the printed stacks separate before folding.

To only create a normal merged PDF with blank pages between documents, use `merge --pad-each-document`.

The booklet output uses landscape A4 sheets and adds blank pages automatically so the page total is a multiple of four. In the print dialog, select **double-sided**, **flip on the long edge**, and print at **Actual size** (not “multiple pages per sheet”). Fold the stack down the centre. For US paper, add `--paper letter`. Use `--margin 0` to maximize the printable area.

The supplied files are processed in the order shown on the command line. Encrypted PDFs are intentionally rejected.
