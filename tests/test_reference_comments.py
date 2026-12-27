"""The splitters read the reference comments that pdf-to-markdown writes."""

import sys
import types
from pathlib import Path

import pytest

# The splitter scripts live next to the tests' directory, not in a package
sys.path.insert(0, str(Path(__file__).parent.parent))
# yaml is only needed to read a manifest (not by the split functions)
sys.modules.setdefault("yaml", types.ModuleType("yaml"))

import split_by_headers
import split_by_paragraphs
import split_by_sentences
from _page_markers import PageMarkers, UnannotatedMarkdown

MARKDOWN = """\
# Book

## Chapter <!-- ref 1 -->

### Sub-chapter <!-- ref 1.1 -->

First sentence. <!-- ref 1.1:1.1 --> Second sentence. <!-- ref 1.1:1.2 -->

<!-- ref 1.1:2 -->
| a | b |
|---|---|
| 1 | 2 |

<!-- page reader=v pdf=5 -->

Third sentence. <!-- ref 1.1:3.1 -->
"""

BASE = {"jejune_source_name": "book.md"}
TABLE = "| a | b |\n|---|---|\n| 1 | 2 |"


def _references(chunks):
    return [
        (chunk["page_content"], chunk["metadata"].get("reference")) for chunk in chunks
    ]


class TestReferenceComments:
    def test_inline_comments_are_stripped_with_the_space_that_glues_them(self):
        text, markers, references = PageMarkers.strip_inline_comments(
            "One. <!-- ref 1:1.1 --> Two. <!-- page reader=v pdf=5 --> <!-- ref 1:1.2 -->"
        )
        assert text == "One. Two."
        assert [(offset, page["pdf_page"]) for offset, page in markers] == [(9, 5)]
        assert [(offset, reference.text) for offset, reference in references] == [
            (4, "1:1.1"),
            (9, "1:1.2"),
        ]

    def test_strip_inline_leaves_the_reference_comments_out_of_the_text(self):
        text, markers = PageMarkers.strip_inline("One. <!-- ref 1:1.1 --> Two.")
        assert text == "One. Two."
        assert markers == []

    def test_a_comment_that_is_no_reference_is_taken_out_and_not_read(self):
        text, _, references = PageMarkers.strip_inline_comments(
            "One. <!-- ref 01:1.1 --> Two."
        )
        assert text == "One. Two."
        assert references == []

    def test_the_reference_of_a_header(self):
        assert PageMarkers.reference_of_header("Sub-chapter <!-- ref 1.1 -->").text == "1.1"
        assert PageMarkers.reference_of_header("Sub-chapter") is None


class TestSplitters:
    def test_sentences_carry_their_reference(self):
        chunks = split_by_sentences.split(MARKDOWN, BASE)
        assert _references(chunks) == [
            ("First sentence.", "1.1:1.1"),
            ("Second sentence.", "1.1:1.2"),
            # A table is a chunk too; the comment of its own tells its reference
            (TABLE, "1.1:2"),
            ("Third sentence.", "1.1:3.1"),
        ]

    def test_paragraphs_carry_their_reference(self):
        chunks = split_by_paragraphs.split(MARKDOWN, BASE)
        assert _references(chunks) == [
            ("First sentence. Second sentence.", "1.1:1"),
            (TABLE, "1.1:2"),
            ("Third sentence.", "1.1:3"),
        ]

    def test_a_section_carries_the_reference_of_its_header(self):
        chunks = split_by_headers.split(MARKDOWN, BASE)
        assert [chunk["metadata"].get("reference") for chunk in chunks] == ["1.1"]

    def test_the_reference_of_a_table_is_not_in_a_chunk_text(self):
        for splitter in (split_by_sentences, split_by_paragraphs, split_by_headers):
            for chunk in splitter.split(MARKDOWN, BASE):
                assert "ref 1.1:2" not in chunk["page_content"]

    def test_reference_comments_never_reach_the_text_of_a_chunk(self):
        for splitter in (split_by_sentences, split_by_paragraphs, split_by_headers):
            for chunk in splitter.split(MARKDOWN, BASE):
                assert "<!--" not in chunk["page_content"]

    def test_the_page_of_a_sentence_is_kept_beside_its_reference(self):
        third = split_by_sentences.split(MARKDOWN, BASE)[-1]["metadata"]
        assert (third["reference"], third["pdf_page"]) == ("1.1:3.1", 5)

    def test_markdown_without_reference_comments_is_refused(self):
        markdown = "## Chapter <!-- ref 1 -->\n\nOne sentence. Another one.\n"
        for splitter in (split_by_sentences, split_by_paragraphs, split_by_headers):
            with pytest.raises(UnannotatedMarkdown):
                splitter.split(markdown, BASE)

    def test_a_header_without_reference_comment_is_refused_but_the_title(self):
        title = "# Book\n\n## Chapter <!-- ref 1 -->\n\nText. <!-- ref 1:1.1 -->\n"
        assert len(split_by_headers.split(title, BASE)) == 1
        with pytest.raises(UnannotatedMarkdown):
            split_by_headers.split("## Chapter\n\nText. <!-- ref 1:1.1 -->\n", BASE)

    def test_the_last_sentence_without_reference_comment_is_refused(self):
        markdown = "## Chapter <!-- ref 1 -->\n\nOne. <!-- ref 1:1.1 --> Two.\n"
        with pytest.raises(UnannotatedMarkdown):
            split_by_sentences.split(markdown, BASE)

    def test_the_chunks_hold_no_number_that_the_splitters_counted(self):
        for splitter in (split_by_sentences, split_by_paragraphs, split_by_headers):
            for chunk in splitter.split(MARKDOWN, BASE):
                assert "paragraph_number" not in chunk["metadata"]
                assert "sentence_number" not in chunk["metadata"]

    def test_the_caption_and_the_rows_of_a_table_have_the_reference_of_the_table(self):
        markdown = (
            "## Chapter <!-- ref 1 -->\n\n"
            "<!-- ref 1:1 -->\nTABLE 1. A TABLE\n\n"
            "| a | b |\n|---|---|\n| 1 | 2 |\n\n"
            "After. <!-- ref 1:2.1 -->\n"
        )
        assert _references(split_by_sentences.split(markdown, BASE)) == [
            ("TABLE 1. A TABLE", "1:1"),
            (TABLE, "1:1"),
            ("After.", "1:2.1"),
        ]
        with pytest.raises(UnannotatedMarkdown):
            # Only the line that follows the comment is its caption
            split_by_sentences.split(
                "## Chapter <!-- ref 1 -->\n\n<!-- ref 1:1 -->\nA.\n\nB.\n\nC.\n",
                BASE,
            )

    def test_the_number_of_an_item_is_no_chunk_and_the_references_stay_the_file_s(
        self,
    ):
        markdown = (
            "## Chapter <!-- ref 1 -->\n\n"
            "1. <!-- ref 1:1.1 --> First item. <!-- ref 1:1.2 -->\n"
            "2. <!-- ref 1:2.1 --> Second item. <!-- ref 1:2.2 -->\n"
        )
        assert _references(split_by_sentences.split(markdown, BASE)) == [
            ("First item.", "1:1.2"),
            ("Second item.", "1:2.2"),
        ]

    def test_the_comment_after_the_marker_of_an_item_does_not_swallow_its_text(self):
        # markdown-it reads a line that starts with a comment as an html block:
        # the text of that line would be lost with the comment
        markdown = (
            "## Chapter <!-- ref 1 -->\n\n"
            "1. <!-- ref 1:1.1 --> If those whose lord,  \n"
            "   What could be more improper? <!-- ref 1:1.2 -->\n"
            "2. <!-- ref 1:2.1 --> Those who are born,  \n"
            "   And not in the act of living. <!-- ref 1:2.2 -->\n"
        )
        chunks = split_by_paragraphs.split(markdown, BASE)
        assert _references(chunks) == [
            ("If those whose lord,  \nWhat could be more improper?", "1:1"),
            ("Those who are born,  \nAnd not in the act of living.", "1:2"),
        ]

    def test_a_dropped_footnote_mark_before_the_comment_keeps_the_reference(self):
        markdown = (
            "## Chapter <!-- ref 1 -->\n\n"
            "First. <!-- ref 1:1.1 --> Second one. <!-- Converter note: footnote 1 "
            "dropped --> <!-- ref 1:1.2 --> Third. <!-- ref 1:1.3 -->\n"
        )
        chunks = split_by_sentences.split(markdown, BASE)
        assert [chunk["metadata"].get("reference") for chunk in chunks][:2] == [
            "1:1.1",
            "1:1.2",
        ]

    def test_a_page_marker_line_before_the_next_item_does_not_merge_the_items(self):
        # The marker stands on a line of its own within item 19, and item 20
        # starts on the next line: it is still an item of its own
        markdown = (
            "## Chapter <!-- ref 1 -->\n\n"
            "19. <!-- ref 1:19.1 --> Nineteen,  \n"
            "    last line. <!-- ref 1:19.2 -->\n"
            "    <!-- page reader=3 pdf=4 -->\n"
            "20. <!-- ref 1:20.1 --> Twenty,  \n"
            "    last. <!-- ref 1:20.2 -->\n"
        )
        chunks = split_by_paragraphs.split(markdown, BASE)
        assert _references(chunks) == [
            ("Nineteen,  \nlast line.", "1:19"),
            ("Twenty,  \nlast.", "1:20"),
        ]
        assert chunks[1]["metadata"]["pdf_page"] == 4
        sentences = split_by_sentences.split(markdown, BASE)
        assert [chunk["page_content"] for chunk in sentences] == [
            "Nineteen,  \nlast line.",
            "Twenty,  \nlast.",
        ]

    def test_a_converter_note_on_its_own_line_does_not_cut_the_paragraph(self):
        # A running header dropped at a page break: the note stands between two
        # lines of one paragraph, after the page marker
        markdown = (
            "## Chapter <!-- ref 1 -->\n\n"
            "First sentence. <!-- ref 1:1.1 -->\n"
            "<!-- page reader=3 pdf=4 -->\n"
            "<!-- Converter note: running header dropped: 'THE BOOK 3', page reader=3 pdf=4 -->\n"
            "<!-- Converter note: rotated text dropped: 'Side', page reader=3 pdf=4 -->\n"
            "Second sentence. <!-- ref 1:1.2 -->\n"
        )
        paragraphs = split_by_paragraphs.split(markdown, BASE)
        assert _references(paragraphs) == [("First sentence. Second sentence.", "1:1")]
        # (the paragraph starts before any marker: no page, as for any paragraph that a marker follows)
        assert "pdf_page" not in paragraphs[0]["metadata"]
        sentences = split_by_sentences.split(markdown, BASE)
        assert [(chunk["page_content"], chunk["metadata"].get("pdf_page")) for chunk in sentences] == [
            ("First sentence.", None),
            ("Second sentence.", 4),
        ]

    def test_a_converter_note_between_two_blocks_is_left_alone(self):
        markdown = (
            "## Chapter <!-- ref 1 -->\n\n"
            "One. <!-- ref 1:1.1 -->\n\n"
            "<!-- Converter note: page dropped, page reader=3 pdf=4 -->\n\n"
            "Two. <!-- ref 1:2.1 -->\n"
        )
        assert _references(split_by_paragraphs.split(markdown, BASE)) == [
            ("One.", "1:1"),
            ("Two.", "1:2"),
        ]

    def test_a_converter_note_before_the_next_item_does_not_merge_the_items(self):
        markdown = (
            "## Chapter <!-- ref 1 -->\n\n"
            "1. <!-- ref 1:1.1 --> One,  \n"
            "   last. <!-- ref 1:1.2 -->\n"
            "   <!-- Converter note: running header dropped: 'X', page reader=3 pdf=4 -->\n"
            "2. <!-- ref 1:2.1 --> Two,  \n"
            "   last. <!-- ref 1:2.2 -->\n"
        )
        assert _references(split_by_paragraphs.split(markdown, BASE)) == [
            ("One,  \nlast.", "1:1"),
            ("Two,  \nlast.", "1:2"),
        ]

    def test_a_footnote_note_glued_to_a_sentence_is_not_in_the_chunk(self):
        markdown = (
            "## Chapter <!-- ref 1 -->\n\n"
            "First sentence. <!-- Converter note: footnote 1 dropped --> <!-- ref 1:1.1 --> "
            "Second one. <!-- ref 1:1.2 -->\n"
            "<!-- Converter note: footnote 2 dropped --> Third. <!-- ref 1:1.3 -->\n"
        )
        sentences = split_by_sentences.split(markdown, BASE)
        assert _references(sentences) == [
            ("First sentence.", "1:1.1"),
            ("Second one.", "1:1.2"),
            ("Third.", "1:1.3"),
        ]
        paragraph = split_by_paragraphs.split(markdown, BASE)[0]["page_content"]
        assert "Converter note" not in paragraph
        assert paragraph == "First sentence. Second one.\nThird."

    def test_a_note_alone_in_a_sentence_chunk_is_gone(self):
        markdown = "## Chapter\n\nOne. <!-- ref 1:1.1 --> <!-- Converter note: footnote 1 dropped -->\n"
        assert [chunk["page_content"] for chunk in split_by_sentences.split(markdown, BASE)] == ["One."]
